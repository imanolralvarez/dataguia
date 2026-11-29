# DataGuía

**Español** · [English](README.en.md)

DataGuía es una app de código abierto para pequeñas y medianas empresas. Subes tus archivos (Excel, CSV, JSON) y la app los revisa, los limpia, los analiza y te explica en lenguaje simple qué datos tienes y qué otros te conviene juntar.

Funciona como un equipo de datos completo:

- **Ingeniero de datos:** ordena, valida, limpia y modela tus datos.
- **Científico de datos:** encuentra patrones, hace pronósticos y detecta cosas raras.
- **Analista de BI:** convierte todo en indicadores y reportes para decidir.

## Qué la hace distinta

- **Es un asesor.** Si subes ventas, te recomienda subir inventario y te explica cómo se conectan.
- **Es transparente.** La IA nunca toca tus datos: propone SQL, el sistema lo revisa y lo ejecuta. Puedes ver cada paso.
- **Es privada.** La IA solo ve la estructura de tus tablas y unas pocas filas de ejemplo. También funciona con un modelo local.
- **Es abierta y gratuita**, sostenida por donaciones.

## Estado del proyecto

En construcción. Hoy subes tus archivos, la app los diagnostica, tú apruebas las correcciones y ves tus números. El plan completo está en [docs/PLAN.md](docs/PLAN.md).

| Fase | Contenido | Estado |
| --- | --- | --- |
| 0 | Esqueleto del repositorio | ✅ |
| 1 | Carga de archivos y diagnóstico (sin IA) | ✅ |
| 2 | Asesor de datos y capa de IA | En curso: conexiones y recomendaciones listas; explicación con IA local y capa oro listas; el agente y la API externa están listos y probados en Docker; falta probar la API con una clave real |
| 3 | Limpieza asistida y cambios de formato | Pendiente |
| 4 | Preguntas en español | Pendiente |
| 5 | BI y ciencia de datos | Pendiente |
| 6 | Cuentas y multiempresa | Pendiente |
| 7 | Seguridad y lanzamiento | Pendiente |

## Cómo correrlo en tu máquina

### Opción rápida en Windows

Con [uv](https://docs.astral.sh/uv/) instalado, haz doble clic en `iniciar.bat`. Enciende todo y abre la página. Para apagar la app, cierra las dos ventanas minimizadas.

### Opción A: con uv (para desarrollar)

Necesitas [uv](https://docs.astral.sh/uv/). uv instala Python 3.12 si no lo tienes.

```bash
uv sync                                   # instala dependencias
cp .env.example .env                      # opcional: ajusta la configuración
uv run uvicorn dataguia.api.main:app --reload   # API en http://localhost:8000
```

En otra terminal:

```bash
uv run streamlit run ui/app.py            # interfaz en http://localhost:8501
```

La documentación automática de la API queda en http://localhost:8000/docs.

### Opción B: con Docker

```bash
docker compose up --build
```

- Interfaz: http://localhost:8501
- API: http://localhost:8000

Para revisar que todo funcione dentro de Docker, con datos de prueba y sin tocar los tuyos ni tu `.env`:

```bash
uv run python docker/smoke.py
```

Construye la imagen, hace el recorrido completo de la abarrotería, deshace, reinicia y borra al final solo lo que creó. Docker Desktop debe estar encendido.

## Pruébalo

La guía paso a paso, con lo que deberías ver en cada pantalla, está en [`docs/COMO-PROBAR.md`](docs/COMO-PROBAR.md).

1. **Sube.** Abre http://localhost:8501 y suelta `tests/fixtures/abarroteria_realista.xlsx`, que trae ventas e inventario.
2. **Revisa.** Todo lo que se encontró, en tres grupos:
   - *Listo para arreglar:* no pierde datos. Se acepta con un botón.
   - *Necesito tu respuesta:* una pregunta a la vez. Puedes dejarlas para después.
   - *Para que sepas:* avisos que no piden nada.
   Abajo está el resumen de lo que va a cambiar. Nada cambia hasta que aprietes «Aplicar».
3. **Tus números.** Las métricas, las pruebas de calidad y el diccionario, que dice de dónde sale cada dato. Desde aquí puedes deshacer lo último que aplicaste.

En «Más», a la izquierda, están el asesor, el detalle de cada tabla (todas las tarjetas, con su SQL), las reglas guardadas y la bitácora, que se descarga como script `.sql`.

Tu archivo original nunca cambia: las correcciones se hacen sobre una copia.

## IA local (opcional)

Todo lo anterior funciona sin IA. Para que el asesor explique tus tablas con un modelo en tu computadora:

1. Instala [Ollama](https://ollama.com).
2. Descarga un modelo: `ollama pull qwen2.5:7b` (varios GB).
3. En tu archivo `.env` pon `DATAGUIA_LLM__PROVIDER=ollama` y reinicia la API.
4. En «Más», a la izquierda, abre «Asesor» y aprieta «Explícame esta tabla».

La IA solo ve los nombres de las columnas, datos generales y 20 filas como máximo, con los datos personales ocultos. Lo que se le mandó queda en la bitácora.

En «Revisa», el panel «Ayúdame a responder» estudia las preguntas pendientes. Primero muestra su plan; cuando aprietas «Empezar», prueba cada arreglo en una copia y recomienda una respuesta con su prueba. No decide nada: tú aprietas el botón. Ahí la IA no ve ninguna celda, solo nombres de columnas y conteos.

Para medir qué tan bien responde un modelo, antes y después de un cambio:

```bash
uv run python -m dataguia.llm.evals
uv run python -m dataguia.agent.evals tests/fixtures/agent
```

## IA externa (opcional)

Manda datos fuera de tu computadora y cuesta dinero, así que viene apagada. Los datos personales siempre van ocultos. Para usar Claude, pon en tu archivo `.env`:

```
DATAGUIA_LLM__PROVIDER=anthropic
DATAGUIA_LLM__MODEL=
DATAGUIA_LLM__ALLOW_REMOTE=true
DATAGUIA_LLM__API_KEY=tu-clave
```

La clave se crea en https://platform.claude.com. No la compartas ni la subas al repositorio. Hay un tope de 50 consultas por empresa y día (`DATAGUIA_LLM__MAX_CALLS_PER_DAY`), y cada una queda en la bitácora con sus tokens.

## Verificaciones

Antes de dar algo por terminado, todo esto debe pasar:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv run bandit -c pyproject.toml -r src ui
uv run pip-audit --skip-editable
```

GitHub Actions corre lo mismo en cada push y pull request.

## Estructura

```
src/dataguia/   código de la app (API, validaciones, Guardián SQL, etc.)
ui/             interfaz en Streamlit
locales/        textos en español e inglés
tests/          pruebas y archivos de ejemplo
docker/         imagen de Docker
docs/           plan y decisiones técnicas
```

Las reglas de arquitectura están en [docs/decisions/0001-arquitectura.md](docs/decisions/0001-arquitectura.md) y las demás decisiones en [docs/decisions/](docs/decisions/).

## Seguridad

Si encuentras una vulnerabilidad, no abras un issue público. Lee [SECURITY.md](SECURITY.md).

## Apoya el proyecto

DataGuía es gratuita. Pronto habrá enlaces de donación en este repositorio.
