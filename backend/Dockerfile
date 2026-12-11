# NEXUS backend (FastAPI) - multi-stage, non-root
FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /wheels
COPY requirements.txt .
# pytest/httpx are test-only; install runtime deps into an isolated prefix
RUN grep -vE '^(pytest)' requirements.txt > runtime.txt \
 && pip install --prefix=/install -r runtime.txt

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    NEXUS_DATA_DIR=/data NEXUS_DB_PATH=/data/nexus_ad.db
COPY --from=deps /install /usr/local
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin nexus \
 && mkdir -p /data && chown 10001:10001 /data
WORKDIR /app
COPY app ./app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/live',timeout=2).status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
