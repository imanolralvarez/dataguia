
# ---------- Stage 3: the public demo (Hugging Face Spaces) ----------
# Appended to docker/Dockerfile by deploy/huggingface/assemble.sh.
FROM runtime AS demo

COPY docker/start-demo.sh ./start-demo.sh

# Everything lives in /tmp: it is writable for whatever user the host runs, and a
# restart leaves nothing behind. No AI and small limits: strangers use it.
ENV HOME=/tmp \
    DATAGUIA_ENV=production \
    DATAGUIA_DATA_DIR=/tmp/dataguia \
    DATAGUIA_DEMO__ENABLED=true \
    DATAGUIA_LLM__PROVIDER=none \
    DATAGUIA_MAX_UPLOAD_MB=10 \
    DATAGUIA_MAX_COMPANY_MB=50

EXPOSE 7860

CMD ["sh", "start-demo.sh"]
