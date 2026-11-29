"""Load user-facing texts from ``locales/<lang>.json`` and translate keys.

Catalog files may be nested; keys are flattened with dots, so
``{"health": {"title": "..."}}`` is looked up as ``"health.title"``.
Texts use ``str.format`` placeholders, e.g. ``"Hola {name}"``, and plurals that
follow a number: ``"{count} {count:fila|filas}"`` gives "1 fila" or "3 filas".
"""

import json
import re
import string
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from dataguia.settings import Locale, get_settings

Catalog = dict[str, str]
# {name:singular|plural}. A "|" is never part of a normal format, such as {value:.1f}.
_PLURAL = re.compile(r"\{(\w+):([^{}|]*)\|([^{}|]*)\}")


class MissingTranslationError(KeyError):
    """A key (or one of its placeholders) is missing for the requested language."""


class UnsupportedLocaleError(ValueError):
    """The requested language is not one of the supported locales."""


def _flatten(tree: Mapping[str, object], prefix: str = "") -> Catalog:
    flat: Catalog = {}
    for key, value in tree.items():
        full_key = f"{prefix}{key}"
        if isinstance(value, Mapping):
            flat.update(_flatten(value, f"{full_key}."))
        elif isinstance(value, str):
            flat[full_key] = value
        else:
            raise ValueError(
                f"Translation '{full_key}' must be a string, got {type(value).__name__}"
            )
    return flat


def placeholders(text: str) -> set[str]:
    """Return the ``{named}`` placeholders used in a text."""
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def find_catalog_problems(catalogs: Mapping[Locale, Catalog]) -> list[str]:
    """List inconsistencies between languages: missing keys or different placeholders."""
    problems: list[str] = []
    all_keys = set().union(*(catalog.keys() for catalog in catalogs.values()))
    for key in sorted(all_keys):
        found = {locale: catalog[key] for locale, catalog in catalogs.items() if key in catalog}
        for locale in catalogs:
            if locale not in found:
                problems.append(f"Key '{key}' is missing in '{locale}'")
        placeholder_sets = {locale: placeholders(text) for locale, text in found.items()}
        if len({frozenset(p) for p in placeholder_sets.values()}) > 1:
            detail = ", ".join(f"{loc}={sorted(p)}" for loc, p in placeholder_sets.items())
            problems.append(f"Key '{key}' has different placeholders: {detail}")
    return problems


def _to_locale(locale: Locale | str) -> Locale:
    try:
        return Locale(locale)
    except ValueError as exc:
        raise UnsupportedLocaleError(f"Unsupported locale: {locale!r}") from exc


class Translator:
    """Holds every catalog in memory and resolves keys per language."""

    def __init__(self, locales_dir: Path) -> None:
        self.catalogs: dict[Locale, Catalog] = {}
        for locale in Locale:
            path = locales_dir / f"{locale.value}.json"
            if not path.is_file():
                raise FileNotFoundError(f"Translation file not found: {path}")
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.catalogs[locale] = _flatten(raw)

    @staticmethod
    def _plurals(text: str, params: Mapping[str, object]) -> str:
        def choose(match: re.Match[str]) -> str:
            name, one, many = match.groups()
            if name not in params:
                raise KeyError(name)
            # Numbers can arrive as text, already escaped by the interface.
            return one if str(params[name]).strip() in ("1", "1.0") else many

        return _PLURAL.sub(choose, text)

    def t(self, key: str, locale: Locale | str, **params: object) -> str:
        """Translate ``key`` into ``locale``, filling ``{placeholders}`` from ``params``."""
        catalog = self.catalogs[_to_locale(locale)]
        if key not in catalog:
            raise MissingTranslationError(f"Missing translation '{key}' for '{locale}'")
        try:
            return self._plurals(catalog[key], params).format_map(params)
        except KeyError as exc:
            raise MissingTranslationError(
                f"Missing parameter {exc} for translation '{key}'"
            ) from exc


@lru_cache
def get_translator() -> Translator:
    """Return the translator built from the configured locales folder."""
    return Translator(get_settings().locales_dir)
