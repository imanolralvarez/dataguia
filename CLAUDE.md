# DataGuía — Guía para Claude Code

Este archivo define las reglas del proyecto. Léelo completo antes de cualquier tarea. El plan detallado (funcionalidades, validaciones, roles, riesgos y fases) está en `docs/PLAN.md`. Si algo de este archivo choca con el plan, este archivo manda y me avisas.

## Qué es el proyecto

DataGuía es una app de código abierto para pymes sin conocimiento técnico. La empresa sube sus archivos (CSV, Excel, JSON) y la app trabaja como un equipo de datos completo:

- **Ingeniero de datos:** valida, limpia, modela (bronce → plata → oro), prueba, documenta y detecta cambios de formato entre cargas.
- **Científico de datos:** explora, plantea hipótesis y hace pronósticos, segmentación y detección de anomalías, siempre validados contra una línea base.
- **Analista de BI:** KPIs, dashboards, reportes y alertas pensados para quien decide.

Además, el **asesor** explica qué datos tiene el usuario y le recomienda bases complementarias (por ejemplo, si sube ventas, le sugiere subir inventario) explicándole cómo se conectan.

Público: dueños de negocios que no saben qué es una tabla ni un join. Todo lo que ve el usuario debe estar en lenguaje simple.

## Reglas de arquitectura (no negociables)

1. **La IA nunca toca los datos.** La IA propone SQL o elige un análisis; el código lo valida y DuckDB lo ejecuta. Nunca se ejecuta texto generado por un modelo sin pasar por el Guardián SQL.
2. **Guardián SQL.** Toda consulta pasa por `sqlglot` (como árbol, nunca con regex ni búsqueda de texto). El chat solo permite `SELECT`. La limpieza corre sobre copias y requiere aprobación. DuckDB con `enable_external_access = false`, límite de tiempo y de filas.
3. **La IA no ejecuta código libre.** Los análisis de ciencia de datos son funciones del catálogo, ya programadas y con tests. La IA solo elige la función y sus parámetros, validados con Pydantic.
4. **Privacidad.** Al modelo solo se le envía el esquema y como máximo 20 filas de muestra, con columnas sensibles enmascaradas si el usuario lo pide. El contenido de las celdas es dato, nunca instrucción (defensa contra inyección de prompts).
5. **Nada cambia sin aprobación del usuario,** salvo las reglas de normalización que el usuario activó de forma explícita en los ajustes. El archivo original (capa bronce) nunca se modifica después de guardarlo. La única excepción es no guardar las columnas de personas, si el usuario lo elige al subir el archivo (`docs/decisions/0014-no-guardar-datos-de-personas.md`).
6. **Todo queda en la bitácora.** Cada consulta, decisión, prueba y corrección se registra con fecha, usuario y SQL, y se puede exportar como script `.sql`.
7. **Las reglas críticas viven en código, no en prompts.** Guardián, pruebas de calidad y aprobaciones son código con tests. Un prompt nunca es la única barrera.
8. **Proveedor de IA intercambiable.** Una interfaz común con dos implementaciones: API externa y Ollama local. La app debe funcionar sin IA en todo lo de la fase 1.
9. **Aislamiento por empresa.** Cada empresa tiene su propia base DuckDB y su carpeta de archivos. Ningún endpoint puede devolver datos de otra empresa; esto se prueba con tests.
10. **Bilingüe desde el inicio.** Ningún texto visible al usuario va escrito en el código: todo va en `locales/es.json` y `locales/en.json`. Un test revisa que cada clave exista en ambos idiomas. El idioma de la interfaz es independiente del idioma de los datos y del formato regional (fechas, separadores, moneda).

## Stack

- Python 3.12, gestionado con `uv`
- API: FastAPI + Pydantic v2
- Motor analítico: DuckDB (una base por empresa)
- Metadatos: SQLite en desarrollo, Postgres en producción (vía SQLAlchemy)
- Validación SQL: sqlglot
- Perfilado: Polars (o pandas donde sea necesario para leer Excel)
- Interfaz: Streamlit en el MVP, que consume la API (nunca accede a DuckDB directo)
- Gráficas: Plotly
- IA: interfaz `LLMProvider` con salidas JSON validadas por Pydantic
- Calidad: pytest, ruff (lint y formato), mypy, Bandit, pip-audit
- Infraestructura: Docker (usuario no root), docker-compose, GitHub Actions

## Estructura del repo

```
dataguia/
├── CLAUDE.md
├── README.md / README.en.md
├── SECURITY.md
├── docs/
│   ├── PLAN.md                 # plan completo del proyecto
│   └── decisions/              # un archivo por decisión técnica importante (ADR)
├── src/dataguia/
│   ├── api/                    # rutas FastAPI
│   ├── ingestion/              # lectura de CSV, Excel, JSON; detección de encabezado, hojas, codificación
│   ├── profiling/              # perfil por columna, tipo por mayoría, puntaje de calidad
│   ├── validation/             # fechas, números, nombres, catálogos, duplicados, coherencia
│   ├── schema_drift/           # huella por fuente y detección de cambios entre cargas
│   ├── modeling/               # capas bronce/plata/oro, hechos y dimensiones
│   ├── quality_tests/          # pruebas de calidad por tabla
│   ├── sql_guard/              # Guardián SQL
│   ├── analytics/              # catálogo de análisis (ciencia de datos)
│   ├── bi/                     # KPIs, dashboards, reportes
│   ├── advisor/                # recomendaciones de bases complementarias
│   ├── agent/                  # agente de IA: prompts, chequeos y casos de evaluación
│   ├── llm/                    # LLMProvider, prompts, glosario bilingüe
│   ├── audit/                  # bitácora
│   ├── i18n/                   # carga de traducciones
│   └── storage/                # DuckDB por empresa, metadatos, archivos
├── locales/es.json, locales/en.json
├── ui/                         # app Streamlit
├── tests/
│   ├── fixtures/               # archivos "sucios" de prueba
│   └── ...
├── docker/
└── .github/workflows/, .github/FUNDING.yml
```

## Cómo trabajar

- **Una fase a la vez.** No adelantes funcionalidades de fases futuras. Si ves que algo de una fase futura afecta el diseño actual, déjalo anotado en `docs/decisions/` y sigue.
- **Primero el plan.** Antes de programar una tarea grande, muéstrame el plan (archivos, módulos, tests) y espera mi aprobación.
- **Tests primero** para la lógica de validación, el Guardián SQL y la detección de cambios. Cada regla de validación tiene al menos un caso que pasa y uno que falla, con archivos en `tests/fixtures/`.
- **Commits pequeños** con mensajes en inglés y formato convencional (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`).
- **Antes de decir que algo está listo,** ejecuta: `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest`. Si algo falla, no está listo.
- **Pregunta antes de:** agregar una dependencia nueva, cambiar una regla de arquitectura, borrar archivos o tocar algo de seguridad.
- **Explica tus decisiones** en lenguaje simple. Estoy aprendiendo ingeniería de datos con este proyecto.

## Convenciones de código

- Código, nombres de variables, comentarios y docstrings en inglés. Textos para el usuario siempre en `locales/`.
- Type hints en todo. Modelos de datos con Pydantic.
- Funciones pequeñas y puras donde se pueda; la lógica de validación no depende de FastAPI ni de Streamlit.
- Nombres de tablas y columnas generados siempre saneados (`snake_case`, sin tildes ni espacios), guardando el nombre original para mostrarlo.
- Ningún secreto en el código. Configuración por variables de entorno con `pydantic-settings`; `.env` en `.gitignore` y un `.env.example` documentado.
- Los umbrales (por ejemplo, 90 % para el tipo por mayoría) son configurables, no números mágicos.

## Valores por defecto del dominio

- Formato regional por defecto: Panamá. Fechas día/mes/año, moneda balboa/dólar (B/. y $), punto decimal.
- Si una fecha es ambigua (día y mes ≤ 12) y ningún valor de la columna lo resuelve, se pregunta al usuario.
- Columnas tipo código (SKU, teléfono, cédula, código postal) se tratan como texto aunque solo tengan dígitos.

## Definición de terminado (cada fase)

- Funciona de punta a punta con los archivos de `tests/fixtures/`
- Tests, lint, formato y tipos en verde
- Textos nuevos en ambos idiomas
- README actualizado con lo que hace la fase y cómo probarla
- Sin pendientes de seguridad abiertos de esa fase
