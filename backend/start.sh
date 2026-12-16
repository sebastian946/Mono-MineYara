#!/bin/sh
# Container entrypoint: migrate, sync the knowledge base, then serve.
set -e

# Several instances may start at once; the migration takes a database lock so only one migrates.
alembic upgrade head

# Embeds only new or changed knowledge fragments. A failure (Voyage down, no key) must not
# keep the API from starting: the agent then answers without the knowledge base.
python -m rag.ingest || echo "Knowledge base sync failed; continuing without updating it."

# PaaS platforms pass the port in $PORT. --proxy-headers takes the client address from the
# platform's proxy (X-Forwarded-For), which the login limits rely on. Only the private networks
# the proxy reaches the container from are trusted, so a client cannot choose its own address.
exec uvicorn main:app \
    --host 0.0.0.0 \
    --port "${PORT:-8000}" \
    --proxy-headers \
    --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}" \
    --workers "${WEB_CONCURRENCY:-1}" \
    --timeout-keep-alive 75
