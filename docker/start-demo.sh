#!/bin/sh
# The public demo in one container: the API stays inside, only the page is public.
set -eu

uvicorn dataguia.api.main:app --host 127.0.0.1 --port 8000 &

# The page needs the API: wait for it (up to a minute).
python - <<'PY'
import time, urllib.request
for _ in range(60):
    try:
        urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=2)
        break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("The API did not start")
PY

# Hugging Face shows the page inside a frame of another site, where the XSRF cookie
# can't be set: without turning it off, uploads fail. Nobody has an account to steal.
exec streamlit run ui/app.py \
    --server.address=0.0.0.0 \
    --server.port=7860 \
    --server.headless=true \
    --server.enableCORS=false \
    --server.enableXsrfProtection=false \
    --server.maxUploadSize="${DATAGUIA_MAX_UPLOAD_MB}" \
    --browser.serverAddress=0.0.0.0
