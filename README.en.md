<p align="center">
  <img src="ui/assets/logo.svg" alt="DataGuía" width="280">
</p>

<p align="center">
  <b>Your data team, in one app.</b><br>
  Upload your spreadsheets as they are, approve what gets fixed and see your numbers.<br>
  No data skills needed, and your files never leave your computer.
</p>

<p align="center">
  <a href="https://dataguia.streamlit.app/?lang=en"><img alt="Demo" src="https://static.streamlit.io/badges/streamlit_badge_black_white.svg"></a>
  <a href="https://github.com/imanolralvarez/dataguia/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/imanolralvarez/dataguia/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-0B6E79">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-0B6E79">
  <img alt="Tests" src="https://img.shields.io/badge/tests-1780%2B-2F9E44">
  <img alt="Coverage" src="https://img.shields.io/badge/coverage-95%25-2F9E44">
  <img alt="Spanish and English" src="https://img.shields.io/badge/languages-ES%20%7C%20EN-4263EB">
</p>

<p align="center">
  <a href="README.md">Español</a> · <b>English</b> ·
  <a href="#try-it-in-2-minutes">Try it</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="docs/GUIA-CON-FOTOS.md">Photo guide (Spanish)</a>
</p>

![Your numbers: indicators, charts and how each one was calculated](docs/img/numbers-en.png)

## The problem

A grocery store, a hardware store or a pharmacy keeps its sales and stock in Excel. Those files have dates written three ways, total rows in the middle, misspelled customer names and codes that lost their leading zeros. Getting a reliable number out of them, like how much did I sell this month, takes a data analyst a small business doesn't have.

**DataGuía does that work and explains every step in plain language.** You only decide.

## How you use it

### 1. Upload your files as they are

Excel, CSV or JSON. Every sheet is read, the header is found even if it isn't on the first row, and each table's kind is detected: sales, stock, customers… It also understands what Panamanian cash registers and e-invoicing systems export (Loyverse, the DGI free biller and the PACs), keeping ITBMS out of sales ([formats, in Spanish](docs/decisions/0010-sistemas-de-caja.md)). No file at hand? One button loads a sample grocery store.

**Month after month:** February's file joins January's. If it brings days that were already there, you are asked whether it replaces them or they add up, and a changed column is pointed out.

![First screen: what the app does in one sentence, the three steps and the button to try it with sample data](docs/img/welcome-en.png)

### 2. Review what we found: nothing changes without your OK

One question at a time, with examples from your own rows: *"Row 193: 6 × 1.05 ≠ 63. Recalculate the total?"*. If you don't know, you move on to the next one. At the end you see exactly what will change and approve it all with one button. It can be undone.

![Review: one question at a time, with buttons or writing the answer](docs/img/review.png)

### 3. See your numbers

Net sales (and how it went against the month before), returns, average ticket, margin and stock, with charts of sales by month, products, sellers and stock. Plus what matters most to a small business: **which products run out first** at the pace they sell, and **how much money sits still** in stock that didn't move in 30 days. Every number shows the exact SQL query behind it and which column of your spreadsheet it comes from. Everything downloads as an Excel report, with its charts ([sample](ejemplos/reporte_de_ejemplo.xlsx)), and as a **one-page report for the owner**, with "What to do": what to restock, where money sits still a table of this month against the one before, and the client's name and color; save it as PDF with Ctrl+P ([sample](ejemplos/informe_de_ejemplo.html)).

### 4. Ask in your own words

*"How much rice did I sell in October?"*, *"and in November?"*, *"what should I order?"*. The AI only understands the question; code works out the numbers from your data, and the answer says what it looked for and in which days. Without AI, the buttons with common questions still answer.

**Client's view:** a simple screen for the owner of the business, with their numbers, what to do, where to ask and their report. No tables or tools.

![Client's view: their numbers, what to do, the box to ask and their report](docs/img/owner.png)

## Your data is yours

- **Kept on your computer:** each company has its own database (DuckDB) and folder. Nothing goes to the internet unless you turn on the external AI.
- **Full backup in one click** ("Your data", in the menu): a `.zip` with your original files, the clean tables, the model and the audit log, with a README and the fingerprint (sha256) of each original to check nothing changed. **It can be restored** into an empty company, on this computer or another one: the files, decisions, tables and numbers come back. It never overwrites a company with data, and it is off in the public demo.
- **Ready for Power BI and Excel:** the model comes as Parquet (keeps dates and numbers) and CSV, with tables linked by their keys.
- **In your own database (Postgres):** with `DATAGUIA_WAREHOUSE_URL`, one button sends the clean model to your business's database, in its own schema, so Power BI or your system always read it up to date. Decisions and the audit log can also live in Postgres (`DATAGUIA_METADATA_URL`). Passwords are never shown.
- **Privacy notice in the app**, and a warning when a file has data about people. How the work follows Panama's Law 81 (in Spanish): [docs/PROTECCION-DE-DATOS.md](docs/PROTECCION-DE-DATOS.md).
- **No lock-in:** if you stop using DataGuía, you take everything with you in open formats.

## Why you can trust the numbers

| | |
| --- | --- |
| **Your file is never touched** | Work happens on copies (bronze → silver → gold layers). The original stays as you uploaded it, except for the columns about people you choose not to keep. |
| **Nothing changes without your approval** | Every fix is approved and can be undone, including everything applied at once. |
| **AI never touches the data** | The AI, if you use it, only proposes or recommends. Code validates and runs. A *SQL Guard* checks every query as a tree (`sqlglot`), not as text. |
| **Everything goes in the audit log** | Every upload, decision and calculation, with date and SQL. It downloads as a `.sql` script that replays everything. |
| **One number, one definition** | Each indicator and chart is defined once in code, with its test. |
| **Quality tests** | The model isn't published if an important test fails, such as lost rows or totals that don't add up. |
| **Compared with your register** | Type how much the business sold in the month according to its register: the app says whether it matches and, if not, where to look. It also points out days without sales in the middle of the month. |
| **Private by design** | Everything runs on your computer. If you turn on the external AI, personal data is always hidden and there is a daily call limit. |
| **Isolated per company** | Each company has its own database and folder. Tests check that no route returns another company's data. |

## Try it in 2 minutes

**Nothing to install:** open the **[public demo](https://dataguia.streamlit.app/?lang=en)**. If nobody has used it for 12 hours it is asleep ("Zzzz"): press **"Yes, get this app back up!"**, wait a few minutes and reload the page. Each visitor gets a private space that deletes itself; don't upload real data. How it's published: [docs/DEMO.md](docs/DEMO.md) (in Spanish).

**On your own server, with HTTPS and a login** (about US$7 a month): [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md) (in Spanish).

**Windows, no terminal:**

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. [Download DataGuía](https://github.com/imanolralvarez/dataguia/archive/refs/heads/main.zip) and unzip the folder.
3. Double-click `iniciar.bat`. The first time it downloads what it needs and takes a few minutes; then the page opens on its own.

**With uv** (Windows, macOS or Linux):

```bash
git clone https://github.com/imanolralvarez/dataguia.git
cd dataguia
uv sync
uv run uvicorn dataguia.api.main:app            # API at http://localhost:8000
uv run streamlit run ui/app.py                  # in another terminal: http://localhost:8501
```

**With Docker:**

```bash
docker compose up --build                       # http://localhost:8501
```

Then press **"Try it with sample data"**. Answer the six questions with the first button, approve, and you reach your numbers: B/. 2,035.50 in net sales over three months (B/. 2,092.20 if you skip the questions). Add `?lang=en` to the address to open it in English.

## How it works

```mermaid
flowchart LR
    U([Business owner]) --> UI[Interface<br/>Streamlit]
    UI -->|HTTP| API[API<br/>FastAPI + Pydantic]
    API --> ING[Reading<br/>Excel · CSV · JSON]
    API --> VAL[Diagnosis<br/>profile and checks]
    API --> MOD[Model<br/>bronze → silver → gold]
    MOD --> G{{SQL Guard<br/>sqlglot}}
    G --> DB[(DuckDB<br/>one database per company)]
    API --> META[(Metadata and audit log<br/>SQLite / Postgres)]
    API -. optional .-> LLM[Local AI Ollama<br/>or Claude]
    LLM -. only proposes .-> API
```

- **The interface never touches the database:** everything goes through the API.
- **Bronze** is your file as it is. **Silver** is the clean tables with your decisions. **Gold** is the star model (sales and stock facts; product, customer, seller and date dimensions) the numbers come from.
- The architecture rules are in [docs/decisions/](docs/decisions/), one decision per file (in Spanish).

## Optional AI

Everything above works without AI. With it, the advisor explains your tables, you can **ask about your business** by writing, and answer the review's questions in your own words. **It decides nothing:** it tells you what it understood and you confirm. It writes no queries or figures: it fills in a form and code does the rest.

| | Local (Ollama) | External (Claude) |
| --- | --- | --- |
| Data | Never leaves your computer | Leaves, always with personal data hidden |
| Cost | Free | Per call, with a daily limit |
| Turn it on | `DATAGUIA_LLM__PROVIDER=ollama` | `provider=anthropic`, `allow_remote=true` and your key in `.env` |

For local AI, install [Ollama](https://ollama.com), pull a model (`ollama pull qwen2.5:7b`) and set the provider in `.env`. For Claude:

```
DATAGUIA_LLM__PROVIDER=anthropic
DATAGUIA_LLM__ALLOW_REMOTE=true
DATAGUIA_LLM__API_KEY=your-key
```

The key is created at https://platform.claude.com and is never committed. There is a limit of 50 calls per company and day, and each one goes in the audit log with its tokens. To measure how well a model answers: `uv run python -m dataguia.llm.evals` and `uv run python -m dataguia.agent.chat_evals`.

## Quality

A full review against the [everything-claude-code](https://github.com/affaan-m/everything-claude-code) criteria, with what is solid and what is missing: [docs/EVALUACION.md](docs/EVALUACION.md) (in Spanish).

| Tool | What for |
| --- | --- |
| **pytest** | More than 1,780 tests, 95 % coverage, with truly messy files in `tests/fixtures/` |
| **ruff** and **mypy** | Style and types across the code |
| **bandit** and **pip-audit** | Security analysis and dependencies with known flaws |
| **Docker smoke test** | `docker/smoke.py` starts everything and walks the whole flow |
| **GitHub Actions** | Runs all of the above on every push |

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run pytest
```

## Technology

Python 3.12 · FastAPI · Pydantic v2 · DuckDB · Postgres · SQLAlchemy · sqlglot · Polars · Streamlit · Plotly · Ollama / Anthropic · Docker · uv

## Status and roadmap

| Phase | What it brings | Status |
| --- | --- | --- |
| 1 | Upload and diagnosis, in Spanish and English | ✅ |
| 2 | Advisor, bronze/silver/gold layers, star model, quality tests, local and external AI, agent | ✅ (the external API still needs a test with a real key) |
| 3 | Format changes between uploads and joining several months | ✅ Months join and changes are pointed out (standardization templates pending) |
| 4 | Questions in Spanish and English, read-only and validated | ✅ With a closed form instead of text to SQL ([why, in Spanish](docs/decisions/0013-conversar-y-dos-modulos.md)) |
| 5 | Saved dashboards, goals, alerts, forecasts, ABC and RFM | Planned (charts, "running out" and "money sitting still" already arrived) |
| 6 | Password accounts and several users | Planned (Postgres for metadata and sending the model to your database already arrived) |
| 7 | Full security review and launch | Planned |

The full plan is in [docs/PLAN.md](docs/PLAN.md) (in Spanish).

## Structure

```
src/dataguia/   API, reading, checks, SQL Guard, model, AI and audit log
ui/             Streamlit interface
locales/        every text, in Spanish and English
tests/          tests and sample files
docker/         image, compose and Docker smoke test
docs/           plan, technical decisions and testing guide
```

## Want to offer it as a service?

DataGuía is also built for people who provide data services to small businesses: one company per client, a monthly report with their name, a "Clients" screen with each one's state, a one-click month close (it applies only what was already approved and times itself), every ready report in one `.zip`, backup and deletion at the end.

![Clients: each business's state, last month's sales and whether it matches the register (screen in Spanish)](docs/img/clients.png) The guide (in Spanish) is in [docs/VENDER.md](docs/VENDER.md).

## Contributing

Ideas, reports and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md). If you find a vulnerability, don't open a public issue: follow [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 Imanol Rodríguez. The libraries it uses are in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
