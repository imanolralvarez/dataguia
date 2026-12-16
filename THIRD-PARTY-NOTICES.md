# Licencias de terceros / Third-party licenses

DataGuía es MIT. Usa estas bibliotecas, que conservan su propia licencia. Ninguna está copiada ni modificada en este repositorio: se instalan con `uv sync`.

DataGuía is MIT. It uses these libraries, each under its own license. None is copied or modified in this repository: `uv sync` installs them.

| Biblioteca / Library | Licencia / License |
| --- | --- |
| jiter, duckdb, fastapi, openpyxl, plotly, polars, pydantic, pydantic-settings, sqlalchemy, sqlglot | MIT |
| httpx, starlette, uvicorn, numpy, pandas, altair, jinja2, click | BSD |
| streamlit, pyarrow, pydeck, watchdog, requests, python-multipart | Apache 2.0 |
| pillow | MIT-CMU |
| **psycopg** (solo si usas Postgres / only with Postgres) | **LGPL 3.0** |
| **certifi** | **MPL 2.0** |

LGPL y MPL permiten usar estas bibliotecas en un producto que se vende. Si algún día modificas el código de psycopg o de certifi y lo distribuyes, tienes que publicar esos cambios.

LGPL and MPL allow these libraries in a product you sell. If you ever modify the code of psycopg or certifi and distribute it, you must publish those changes.

Modelo de IA local / local AI model: `qwen2.5:7b`, Apache 2.0. No viene incluido / not included.

Lista completa con versiones / full list with versions: `uv.lock`.
