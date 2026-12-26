<p align="center">
  <img src="ui/assets/logo.svg" alt="DataGuía" width="280">
</p>

<p align="center">
  <b>Tu equipo de datos, en una app.</b><br>
  Sube tus Excel tal como los tienes, aprueba lo que se arregla y mira tus números.<br>
  Sin saber de datos, y sin que tus archivos salgan de tu computadora.
</p>

<p align="center">
  <a href="https://dataguia.streamlit.app"><img alt="Demo" src="https://static.streamlit.io/badges/streamlit_badge_black_white.svg"></a>
  <a href="https://github.com/imanolralvarez/dataguia/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/imanolralvarez/dataguia/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-0B6E79">
  <img alt="Licencia MIT" src="https://img.shields.io/badge/licencia-MIT-0B6E79">
  <img alt="Tests" src="https://img.shields.io/badge/tests-1780%2B-2F9E44">
  <img alt="Cobertura" src="https://img.shields.io/badge/cobertura-95%25-2F9E44">
  <img alt="Español e inglés" src="https://img.shields.io/badge/idiomas-ES%20%7C%20EN-4263EB">
</p>

<p align="center">
  <b>Español</b> · <a href="README.en.md">English</a> ·
  <a href="#pruébalo-en-2-minutos">Pruébalo</a> ·
  <a href="#cómo-funciona">Cómo funciona</a> ·
  <a href="docs/GUIA-CON-FOTOS.md">Guía con fotos</a>
</p>

<p align="center">
  📷 <b><a href="docs/GUIA-CON-FOTOS.md">Míralo paso a paso, con fotos</a></b> &nbsp;·&nbsp; 👉 <b><a href="https://dataguia.streamlit.app">Pruébalo en el navegador</a></b>
</p>

![Tus números: indicadores, gráficas y el detalle de cómo se calcularon](docs/img/numbers.png)

## El problema

Una abarrotería, una ferretería o una farmacia tienen sus ventas e inventario en Excel. Esos archivos traen fechas escritas de tres formas, filas de totales en medio, clientes con el nombre mal escrito y códigos que perdieron sus ceros. Sacar un número confiable de ahí, como cuánto vendí este mes, pide un analista de datos que una pyme no tiene.

**DataGuía hace ese trabajo y te explica cada paso en lenguaje simple.** Tú solo decides.

## Cómo se usa

### 1. Sube tus archivos tal como los tienes

Excel, CSV o JSON. Se leen todas las hojas, se encuentra el encabezado aunque no esté en la primera fila y se detecta de qué es cada tabla: ventas, inventario, clientes… También entiende lo que exporta la caja o la factura electrónica en Panamá (Loyverse, el facturador gratuito de la DGI y los PAC), con el ITBMS fuera de la venta ([formatos](docs/decisions/0010-sistemas-de-caja.md)). Si no tienes un archivo a mano, un botón carga una abarrotería de ejemplo.

**Mes a mes:** el archivo de febrero se junta con el de enero. Si trae días que ya estaban, se pregunta si los reemplaza o se suman, y si cambió una columna, se avisa.

![Primera pantalla: qué hace la app en una frase, los tres pasos y el botón para probar con datos de ejemplo](docs/img/welcome.png)

### 2. Revisa lo que encontramos: nada cambia sin tu permiso

Una pregunta a la vez, con ejemplos de tus propias filas: *«Fila 193: 6 × 1.05 ≠ 63. ¿Calculo el total de nuevo?»*. Si no sabes, sigues con la próxima. Al final ves exactamente qué va a cambiar y lo apruebas todo con un botón. Se puede deshacer.

![Revisa: una pregunta a la vez, con botones o escribiendo la respuesta](docs/img/review.png)

### 3. Mira tus números

Venta neta (y cómo te fue contra el mes anterior), devoluciones, ticket promedio, margen y existencias, con gráficas de ventas por mes, productos, vendedores y existencias. Además, lo que más le importa a un negocio pequeño: **qué productos se acaban primero** al ritmo en que se venden, y **cuánto dinero está quieto** en inventario que no se movió en 30 días. Cada número muestra la consulta SQL exacta que lo calculó y de qué columna de tu Excel sale. Todo se descarga como un reporte de Excel, con sus gráficas ([ejemplo](ejemplos/reporte_de_ejemplo.xlsx)), y como un **informe de una página para el dueño**, con «Lo que hay que hacer»: qué reponer, dónde hay dinero quieto una tabla de este mes contra el anterior, y el nombre y el color del cliente; se guarda en PDF con Ctrl+P ([ejemplo](ejemplos/informe_de_ejemplo.html)).

### 4. Pregunta con tus palabras

*«¿Cuánto arroz vendí en octubre?»*, *«¿y en noviembre?»*, *«¿qué tengo que pedir?»*. La IA solo entiende la pregunta; los números los calcula el código con tus datos, y la respuesta dice qué buscó y en qué días. Sin IA, los botones de preguntas frecuentes también contestan.

**Vista del cliente:** una pantalla sencilla para el dueño del negocio, con sus números, qué hacer, dónde preguntar y su informe. Sin tablas ni herramientas.

![Vista del cliente: sus números, qué hacer, la caja para preguntar y su informe](docs/img/owner.png)

## Tus datos son tuyos

- **Se guardan en tu computadora:** cada empresa tiene su propia base de datos (DuckDB) y su carpeta. Nada va a internet salvo que enciendas la IA externa.
- **Respaldo completo en un clic** («Tus datos», en el menú): un `.zip` con tus archivos originales, las tablas limpias, el modelo y la bitácora, con un `LEEME` y la huella (sha256) de cada original para comprobar que nada cambió. **Se puede restaurar** en una empresa vacía, en esta computadora o en otra: vuelven los archivos, las decisiones, las tablas y los números. Nunca pisa una empresa con datos, y en la demo pública está apagado.
- **Listo para Power BI y Excel:** el modelo viene en Parquet (conserva fechas y números) y en CSV, con las tablas conectadas por sus claves.
- **En tu propia base de datos (Postgres):** con `DATAGUIA_WAREHOUSE_URL`, un botón envía el modelo limpio a la base de tu negocio, en su propio esquema, para que Power BI o tu sistema lo lean siempre al día. Las decisiones y la bitácora también pueden vivir en Postgres (`DATAGUIA_METADATA_URL`). Las contraseñas nunca se muestran.
- **Aviso de privacidad en la app** y avisos cuando un archivo trae datos de personas. Cómo se trabaja con la Ley 81 de Panamá: [docs/PROTECCION-DE-DATOS.md](docs/PROTECCION-DE-DATOS.md).
- **Sin quedar atado:** si dejas de usar DataGuía, te llevas todo en formatos abiertos.

## Por qué puedes confiar en los números

| | |
| --- | --- |
| **Tu archivo nunca se toca** | Se trabaja sobre copias (capas bronce → plata → oro). El original queda como lo subiste, salvo las columnas de personas que elijas no guardar. |
| **Nada cambia sin tu aprobación** | Cada arreglo se aprueba y se puede deshacer, también todo lo aplicado de una vez. |
| **La IA nunca toca los datos** | La IA, si la usas, solo propone o recomienda. El código valida y ejecuta. Un *Guardián SQL* revisa cada consulta como árbol (`sqlglot`), no como texto. |
| **Todo queda en la bitácora** | Cada carga, decisión y cálculo, con fecha y SQL. Se descarga como script `.sql` que repite todo. |
| **Un número, una definición** | Cada indicador y cada gráfica se definen una sola vez en código, con su prueba. |
| **Pruebas de calidad** | El modelo no se publica si falla una prueba importante, como filas que se pierden o totales que no cuadran. |
| **Se compara con tu caja** | Escribe cuánto vendió el negocio en el mes según su caja: la app dice si coincide y, si no, dónde buscar. También avisa de los días sin ventas en medio del mes. |
| **Privado por diseño** | Todo corre en tu computadora. Si enciendes la IA externa, los datos personales siempre van ocultos y hay un tope diario de consultas. |
| **Aislado por empresa** | Cada empresa tiene su propia base y su carpeta. Los tests comprueban que ninguna ruta devuelve datos de otra. |

## Pruébalo en 2 minutos

**Sin instalar nada:** abre la **[demo pública](https://dataguia.streamlit.app)**. Si nadie la ha usado en días, sale dormida («Zzzz»): toca **«Yes, get this app back up!»**, espera uno o dos minutos y recarga la página. Cada visitante tiene su propio espacio, que se borra solo; no subas datos reales. Cómo se publica: [docs/DEMO.md](docs/DEMO.md).

**En tu propio servidor, con HTTPS y login** (unos US$7 al mes): [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md).

**Windows, sin terminal:**

1. Instala [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. [Descarga DataGuía](https://github.com/imanolralvarez/dataguia/archive/refs/heads/main.zip) y descomprime la carpeta.
3. Haz doble clic en `iniciar.bat`. La primera vez descarga lo que necesita y tarda unos minutos; después abre la página sola.

**Con uv** (Windows, macOS o Linux):

```bash
git clone https://github.com/imanolralvarez/dataguia.git
cd dataguia
uv sync
uv run uvicorn dataguia.api.main:app            # API en http://localhost:8000
uv run streamlit run ui/app.py                  # en otra terminal: http://localhost:8501
```

**Con Docker:**

```bash
docker compose up --build                       # http://localhost:8501
```

Luego aprieta **«Probar con datos de ejemplo»**. Contesta las seis preguntas con el primer botón, aprueba y llegas a tus números: B/. 2,035.50 de venta neta en tres meses (si saltas las preguntas, B/. 2,092.20). La guía con lo que deberías ver en cada pantalla está en [docs/COMO-PROBAR.md](docs/COMO-PROBAR.md). Para abrirla en inglés, agrega `?lang=en` a la dirección.

## Cómo funciona

```mermaid
flowchart LR
    U([Dueño del negocio]) --> UI[Interfaz<br/>Streamlit]
    UI -->|HTTP| API[API<br/>FastAPI + Pydantic]
    API --> ING[Lectura<br/>Excel · CSV · JSON]
    API --> VAL[Diagnóstico<br/>perfil y validaciones]
    API --> MOD[Modelo<br/>bronce → plata → oro]
    MOD --> G{{Guardián SQL<br/>sqlglot}}
    G --> DB[(DuckDB<br/>una base por empresa)]
    API --> META[(Metadatos y bitácora<br/>SQLite / Postgres)]
    API -. opcional .-> LLM[IA local Ollama<br/>o Claude]
    LLM -. solo propone .-> API
```

- **La interfaz nunca toca la base:** todo pasa por la API.
- **Bronce** es tu archivo tal cual. **Plata** son las tablas limpias con tus decisiones. **Oro** es el modelo estrella (hechos de ventas e inventario, dimensiones de producto, cliente, vendedor y fecha) del que salen los números.
- Las reglas de arquitectura están en [docs/decisions/](docs/decisions/), una decisión por archivo.

## IA opcional

Todo lo anterior funciona sin IA. Con ella, el asesor explica tus tablas, puedes **preguntar por tu negocio** escribiendo y contestar las preguntas de «Revisa» con tus palabras. **No decide nada:** te dice qué entendió y tú confirmas. No escribe consultas ni cifras: llena un formulario y el código hace el resto.

| | Local (Ollama) | Externa (Claude) |
| --- | --- | --- |
| Datos | No salen de tu computadora | Salen, siempre con los datos personales ocultos |
| Costo | Gratis | Por consulta, con tope diario |
| Encenderla | `DATAGUIA_LLM__PROVIDER=ollama` | `provider=anthropic`, `allow_remote=true` y tu clave en `.env` |

Para la IA local, instala [Ollama](https://ollama.com), descarga un modelo (`ollama pull qwen2.5:7b`) y pon el proveedor en `.env`. Para Claude:

```
DATAGUIA_LLM__PROVIDER=anthropic
DATAGUIA_LLM__ALLOW_REMOTE=true
DATAGUIA_LLM__API_KEY=tu-clave
```

La clave se crea en https://platform.claude.com y nunca se sube al repositorio. Hay un tope de 50 consultas por empresa y día, y cada una queda en la bitácora con sus tokens. Para medir qué tan bien responde un modelo: `uv run python -m dataguia.llm.evals` y `uv run python -m dataguia.agent.chat_evals`. Las decisiones y sus límites están en [0006](docs/decisions/0006-agente-y-api-externa.md) y [0013](docs/decisions/0013-conversar-y-dos-modulos.md).

## Calidad

Hay una evaluación completa con los criterios de [everything-claude-code](https://github.com/affaan-m/everything-claude-code), con lo que está bien y lo que falta: [docs/EVALUACION.md](docs/EVALUACION.md).

| Herramienta | Para qué |
| --- | --- |
| **pytest** | Más de 1,780 tests, 95 % de cobertura, con archivos «sucios» de verdad en `tests/fixtures/` |
| **ruff** y **mypy** | Estilo y tipos en todo el código |
| **bandit** y **pip-audit** | Análisis de seguridad y dependencias con fallas conocidas |
| **Prueba en Docker** | `docker/smoke.py` levanta todo y hace el recorrido completo |
| **GitHub Actions** | Corre todo lo anterior en cada push |

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```

## Tecnología

Python 3.12 · FastAPI · Pydantic v2 · DuckDB · Postgres · SQLAlchemy · sqlglot · Polars · Streamlit · Plotly · Ollama / Anthropic · Docker · uv

## Estado y hoja de ruta

| Fase | Qué trae | Estado |
| --- | --- | --- |
| 1 | Carga y diagnóstico, en español e inglés | ✅ |
| 2 | Asesor, capas bronce/plata/oro, modelo estrella, pruebas de calidad, IA local y externa, agente | ✅ (falta probar la API externa con una clave real) |
| 3 | Cambios de formato entre cargas y juntar varios meses | ✅ Juntar meses y avisar de cambios (faltan plantillas de estandarización) |
| 4 | Preguntas en español e inglés, solo lectura y validadas | ✅ Con un formulario cerrado en vez de texto a SQL ([por qué](docs/decisions/0013-conversar-y-dos-modulos.md)) |
| 5 | Tableros guardados, metas, alertas, pronósticos, ABC y RFM | Pendiente (ya llegaron las gráficas, «por agotarse» y «dinero quieto») |
| 6 | Cuentas con contraseña y varios usuarios | Pendiente (ya llegaron Postgres para metadatos y el envío del modelo a tu base) |
| 7 | Revisión de seguridad completa y lanzamiento | Pendiente |

El plan completo está en [docs/PLAN.md](docs/PLAN.md).

## Estructura

```
src/dataguia/   API, lectura, validaciones, Guardián SQL, modelo, IA y bitácora
ui/             interfaz en Streamlit
locales/        todos los textos, en español e inglés
tests/          pruebas y archivos de ejemplo
docker/         imagen, compose y prueba en Docker
docs/           plan, decisiones técnicas y guía para probar
```

## ¿Lo quieres ofrecer como servicio?

DataGuía está pensada también para quien da servicios de datos a pymes: una empresa por cliente, informe mensual con su nombre, una pantalla «Clientes» con el estado de cada uno, cierre de mes con un clic (aplica solo lo ya aprobado y mide cuánto tardó), todos los informes listos en un `.zip`, respaldo y borrado al terminar.

![Clientes: el estado de cada empresa, su venta del último mes y si cuadra con la caja](docs/img/clients.png) La guía está en [docs/VENDER.md](docs/VENDER.md).

## Contribuir

Las ideas, los reportes y los pull requests son bienvenidos. Lee [CONTRIBUTING.md](CONTRIBUTING.md). Si encuentras una vulnerabilidad, no abras un issue público: sigue [SECURITY.md](SECURITY.md).

## Licencia

[MIT](LICENSE) © 2026 Imanol Rodríguez. Las bibliotecas que usa están en [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
