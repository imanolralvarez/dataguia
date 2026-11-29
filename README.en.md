# DataGuía

[Español](README.md) · **English**

DataGuía is an open-source app for small and medium businesses. You upload your files (Excel, CSV, JSON) and the app checks them, cleans them, analyzes them and explains in plain language what data you have and what other data you should bring together.

It works like a full data team:

- **Data engineer:** organizes, validates, cleans and models your data.
- **Data scientist:** finds patterns, makes forecasts and spots unusual things.
- **BI analyst:** turns everything into indicators and reports for decision-making.

## What makes it different

- **It's an advisor.** If you upload sales, it recommends uploading inventory and explains how they connect.
- **It's transparent.** The AI never touches your data: it proposes SQL, the system checks it and runs it. You can see every step.
- **It's private.** The AI only sees the structure of your tables and a few sample rows. It also works with a local model.
- **It's open and free**, supported by donations.

## Project status

Under construction. Today you upload your files, the app diagnoses them, you approve the fixes and you see your numbers. The full plan (in Spanish) is in [docs/PLAN.md](docs/PLAN.md).

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Repository skeleton | ✅ |
| 1 | File upload and diagnosis (no AI) | ✅ |
| 2 | Data advisor and AI layer | In progress: connections and recommendations are ready; local AI explanation and gold layer are ready; agent and external API are ready and tested in Docker; testing the API with a real key is missing |
| 3 | Assisted cleaning and format changes | Pending |
| 4 | Questions in plain language | Pending |
| 5 | BI and data science | Pending |
| 6 | Accounts and multi-company | Pending |
| 7 | Security and launch | Pending |

## Running it on your machine

### Quick option on Windows

With [uv](https://docs.astral.sh/uv/) installed, double-click `iniciar.bat`. It turns everything on and opens the page. To turn the app off, close the two minimized windows.

### Option A: with uv (for development)

You need [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 if you don't have it.

```bash
uv sync                                   # install dependencies
cp .env.example .env                      # optional: adjust configuration
uv run uvicorn dataguia.api.main:app --reload   # API at http://localhost:8000
```

In another terminal:

```bash
uv run streamlit run ui/app.py            # UI at http://localhost:8501
```

Interactive API docs are at http://localhost:8000/docs.

### Option B: with Docker

```bash
docker compose up --build
```

- UI: http://localhost:8501
- API: http://localhost:8000

To check that everything works inside Docker, with test data and without touching yours or your `.env`:

```bash
uv run python docker/smoke.py
```

It builds the image, walks the whole grocery-store flow, undoes, restarts and at the end removes only what it created. Docker Desktop must be running.

## Try it

A step-by-step guide (in Spanish), with what you should see on each screen, is in [`docs/COMO-PROBAR.md`](docs/COMO-PROBAR.md).

1. **Upload.** Open http://localhost:8501 and drop `tests/fixtures/abarroteria_realista.xlsx`, which has sales and inventory.
2. **Review.** Everything that was found, in three groups:
   - *Ready to fix:* loses no data. Accepted with one button.
   - *I need your answer:* one question at a time. You can leave them for later.
   - *Good to know:* notices that ask for nothing.
   Below is the summary of what will change. Nothing changes until you press “Apply”.
3. **Your numbers.** The metrics, the quality tests and the dictionary, which says where each item comes from. From here you can undo what you applied last.

“More”, on the left, has the advisor, the detail of each table (every card, with its SQL), the saved rules and the audit log, which can be downloaded as a `.sql` script.

Your original file never changes: fixes are made on a copy.

## Local AI (optional)

Everything above works without AI. To let the advisor explain your tables with a model on your computer:

1. Install [Ollama](https://ollama.com).
2. Download a model: `ollama pull qwen2.5:7b` (several GB).
3. In your `.env` file set `DATAGUIA_LLM__PROVIDER=ollama` and restart the API.
4. In “More”, on the left, open “Advisor” and press “Explain this table to me”.

The AI only sees the column names, general facts and 20 rows at most, with personal data hidden. What was sent is kept in the audit log.

To measure how well a model answers, before and after a change:

```bash
uv run python -m dataguia.llm.evals
uv run python -m dataguia.agent.evals tests/fixtures/agent
```

In “Review”, the “Help me answer” panel studies the pending questions. It shows its plan first; when you press “Start”, it tries each fix on a copy and recommends an answer with its proof. It decides nothing: you press the button. There the AI sees no cells, only column names and counts.

## External AI (optional)

It sends data outside your computer and costs money, so it is off by default. Personal data is always hidden. To use Claude, put this in your `.env` file:

```
DATAGUIA_LLM__PROVIDER=anthropic
DATAGUIA_LLM__MODEL=
DATAGUIA_LLM__ALLOW_REMOTE=true
DATAGUIA_LLM__API_KEY=your-key
```

The key is created at https://platform.claude.com. Don't share it or upload it to the repository. There is a limit of 50 calls per company and day (`DATAGUIA_LLM__MAX_CALLS_PER_DAY`), and each one is in the audit log with its tokens.

## Checks

Before anything is considered done, all of these must pass:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv run bandit -c pyproject.toml -r src ui
uv run pip-audit --skip-editable
```

GitHub Actions runs the same checks on every push and pull request.

## Layout

```
src/dataguia/   app code (API, validations, SQL Guard, etc.)
ui/             Streamlit interface
locales/        Spanish and English texts
tests/          tests and sample files
docker/         Docker image
docs/           plan and technical decisions
```

The architecture rules are in [docs/decisions/0001-arquitectura.md](docs/decisions/0001-arquitectura.md) and the other decisions in [docs/decisions/](docs/decisions/) (Spanish).

## Security

If you find a vulnerability, please don't open a public issue. Read [SECURITY.md](SECURITY.md).

## Support the project

DataGuía is free. Donation links will be added to this repository soon.
