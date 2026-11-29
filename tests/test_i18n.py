"""Tests for the translation module and for the real locale files."""

import json
from pathlib import Path

import pytest

from dataguia.i18n import (
    MissingTranslationError,
    Translator,
    UnsupportedLocaleError,
    find_catalog_problems,
)
from dataguia.settings import Locale, get_settings


def _write_catalogs(tmp_path: Path, es: dict[str, object], en: dict[str, object]) -> Path:
    (tmp_path / "es.json").write_text(json.dumps(es), encoding="utf-8")
    (tmp_path / "en.json").write_text(json.dumps(en), encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------- real locale files


def test_real_catalogs_have_same_keys_and_placeholders() -> None:
    """Every key must exist in both languages with the same {placeholders}."""
    translator = Translator(get_settings().locales_dir)
    assert find_catalog_problems(translator.catalogs) == []


def test_real_catalogs_have_no_empty_texts() -> None:
    translator = Translator(get_settings().locales_dir)
    for locale, catalog in translator.catalogs.items():
        empty = [key for key, text in catalog.items() if not text.strip()]
        assert empty == [], f"Empty texts in {locale}: {empty}"


# ---------------------------------------------------------------- catalog checks


def test_detects_key_missing_in_one_language(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"a": "Hola", "b": "Adiós"}, {"a": "Hello"})
    problems = find_catalog_problems(Translator(folder).catalogs)
    assert any("b" in p and "en" in p for p in problems)


def test_detects_placeholder_mismatch(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"greet": "Hola {name}"}, {"greet": "Hello {nombre}"})
    problems = find_catalog_problems(Translator(folder).catalogs)
    assert any("greet" in p for p in problems)


def test_consistent_catalogs_have_no_problems(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"greet": "Hola {name}"}, {"greet": "Hello {name}"})
    assert find_catalog_problems(Translator(folder).catalogs) == []


# ---------------------------------------------------------------- translate


def test_nested_keys_are_flattened(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"app": {"title": "Hola"}}, {"app": {"title": "Hello"}})
    translator = Translator(folder)
    assert translator.t("app.title", Locale.ES) == "Hola"
    assert translator.t("app.title", Locale.EN) == "Hello"


def test_params_are_interpolated(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"greet": "Hola {name}"}, {"greet": "Hello {name}"})
    assert Translator(folder).t("greet", Locale.EN, name="Ana") == "Hello Ana"


def test_missing_key_raises(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"a": "Hola"}, {"a": "Hello"})
    with pytest.raises(MissingTranslationError):
        Translator(folder).t("does.not.exist", Locale.ES)


def test_missing_param_raises(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"greet": "Hola {name}"}, {"greet": "Hello {name}"})
    with pytest.raises(MissingTranslationError):
        Translator(folder).t("greet", Locale.ES)


def test_unsupported_locale_raises(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"a": "Hola"}, {"a": "Hello"})
    with pytest.raises(UnsupportedLocaleError):
        Translator(folder).t("a", "fr")


def test_locale_accepts_plain_string(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"a": "Hola"}, {"a": "Hello"})
    assert Translator(folder).t("a", "en") == "Hello"


def test_missing_catalog_file_raises(tmp_path: Path) -> None:
    (tmp_path / "es.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        Translator(tmp_path)


def test_non_string_leaf_is_rejected(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"a": 1}, {"a": "Hello"})
    with pytest.raises(ValueError):
        Translator(folder)


# ---------------------------------------------------------------- plurals


@pytest.mark.parametrize(
    ("count", "expected"),
    [(1, "Queda 1 pregunta"), (2, "Quedan 2 preguntas"), (0, "Quedan 0 preguntas")],
)
def test_singular_and_plural(tmp_path: Path, count: int, expected: str) -> None:
    text = "{count:Queda|Quedan} {count} {count:pregunta|preguntas}"
    folder = _write_catalogs(tmp_path, {"left": text}, {"left": "{count} {count:one|ones}"})
    translator = Translator(folder)
    assert translator.t("left", Locale.ES, count=count) == expected
    assert find_catalog_problems(translator.catalogs) == []


def test_a_number_written_as_text_counts_too(tmp_path: Path) -> None:
    # The interface escapes every value from a file, so numbers can arrive as text.
    folder = _write_catalogs(tmp_path, {"x": "{n:fila|filas}"}, {"x": "{n:row|rows}"})
    translator = Translator(folder)
    assert translator.t("x", Locale.ES, n="1") == "fila"
    assert translator.t("x", Locale.ES, n="12") == "filas"


def test_a_plural_needs_its_number(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"x": "{n:fila|filas}"}, {"x": "{n:row|rows}"})
    with pytest.raises(MissingTranslationError):
        Translator(folder).t("x", Locale.ES)


def test_other_formats_still_work(tmp_path: Path) -> None:
    folder = _write_catalogs(tmp_path, {"x": "{n:.1f}"}, {"x": "{n:.1f}"})
    assert Translator(folder).t("x", Locale.ES, n=2.25) == "2.2"
