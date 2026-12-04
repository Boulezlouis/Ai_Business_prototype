# GramIQ backend (API + dashboard + AI-modellen), productie-image.
# Bouwen vanuit real_data_prototype/GramIQ_RealData:
#     docker build -f deploy/Dockerfile -t gramiq-backend:1.0.0 .
FROM python:3.12-slim AS basis

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    GRAMIQ_MODUS=productie GRAMIQ_DB=/var/lib/gramiq/gramiq.db GRAMIQ_LOG_MAP=/var/lib/gramiq/logs \
    GRAMIQ_DATA=/data

COPY deploy/requirements-prod.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt

# eigen gebruiker zonder rechten (nooit als root draaien)
RUN useradd --system --uid 10001 --home /app gramiq && mkdir -p /var/lib/gramiq /data \
    && chown gramiq /var/lib/gramiq
WORKDIR /app
COPY --chown=root:root backend/ backend/
COPY --chown=root:root ai/*.py ai/*.json ai/
COPY --chown=root:root data/annex1.csv data/annex3.csv data/annex4.csv data/vraagprofiel.json data/
COPY --chown=root:root frontend/dist/ frontend/dist/
COPY --chown=root:root ops/ ops/

USER gramiq
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
# --proxy-headers: achter Caddy is het echte IP van de gebruiker nodig voor de rate limit
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header", "--log-level", "warning"]
