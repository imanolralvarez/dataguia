# Cómo contribuir · How to contribute

**Español** · [English](#english)

Gracias por querer ayudar. DataGuía es para dueños de negocios que no saben de datos, así que cada cambio se mide por una pregunta: ¿lo entendería alguien que nunca vio una tabla?

## Antes de empezar

1. Lee las reglas de arquitectura en [CLAUDE.md](CLAUDE.md) y en [docs/decisions/](docs/decisions/). Hay diez que no se negocian; por ejemplo, **la IA nunca toca los datos** y **nada cambia sin aprobación del usuario**.
2. Para algo grande, abre primero un issue y cuenta qué quieres hacer. Así nadie trabaja de más.

## Preparar el entorno

```bash
uv sync                 # instala Python 3.12 y las dependencias
uv run pytest -x -q     # las pruebas deben pasar antes de cambiar nada
```

## Cómo trabajamos

- **Tests primero** en validaciones, el Guardián SQL y la detección de cambios: un caso que pasa y uno que falla, con archivos en `tests/fixtures/`.
- **Ningún texto visible en el código.** Todo va en `locales/es.json` y `locales/en.json`, con las mismas claves. Un test lo revisa.
- **Código, nombres y comentarios en inglés.** Los textos para el usuario, en lenguaje simple.
- **Commits pequeños**, en inglés y con formato convencional: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
- **Dependencias nuevas:** pregunta antes en el issue.

## Antes de abrir el pull request

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
uv run bandit -c pyproject.toml -r src ui
uv run pip-audit --skip-editable --ignore-vuln GHSA-rr9w-vmjp-9cg9
```

Si algo falla, no está listo. GitHub Actions corre lo mismo.

---

## English

Thanks for wanting to help. DataGuía is for business owners who don't know about data, so every change is measured by one question: would someone who has never seen a table understand it?

**Before you start:** read the architecture rules in [CLAUDE.md](CLAUDE.md) and [docs/decisions/](docs/decisions/) (in Spanish). Ten of them are not negotiable; for example, **AI never touches the data** and **nothing changes without the user's approval**. For anything big, open an issue first.

**Setup:** `uv sync`, then `uv run pytest -x -q`.

**How we work:** tests first for checks, the SQL Guard and change detection; no visible text in code (everything goes in `locales/es.json` and `locales/en.json`); code and comments in English; small conventional commits; ask before adding a dependency.

**Before the pull request:** run the commands above. If something fails, it isn't ready.
