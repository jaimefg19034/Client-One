FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    DATABASE_PATH=/var/lib/client-one/client_one.sqlite3

WORKDIR /srv/client-one

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 clientone \
    && useradd --system --uid 10001 --gid clientone --home-dir /nonexistent --shell /usr/sbin/nologin clientone \
    && mkdir -p /var/lib/client-one \
    && chown -R clientone:clientone /var/lib/client-one /srv/client-one

COPY requirements-prod.txt ./requirements-prod.txt
RUN python -m pip install --no-cache-dir -r requirements-prod.txt

COPY --chown=clientone:clientone app ./app

USER 10001:10001

EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header"]
