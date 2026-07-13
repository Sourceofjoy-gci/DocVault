FROM python:3.11.15-alpine@sha256:25976e9d34a0fab1f278cae931f34c8303d97bf0c0d7f85b6b4dcf641d7702a4

ARG VERSION=dev
ARG REVISION=unknown
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.title="DocuVault backend" \
      org.opencontainers.image.description="DocuVault API and Celery worker runtime" \
      org.opencontainers.image.source="https://github.com/Sourceofjoy-gci/DocVault" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.created="${BUILD_DATE}"

WORKDIR /app

ENV PYTHONPATH=/app \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements-runtime.lock .
RUN python -m pip install --no-cache-dir --require-hashes \
    --requirement requirements-runtime.lock \
    && python -m pip uninstall --yes ecdsa pip setuptools wheel \
    && addgroup --system --gid 10001 docuvault \
    && adduser --system --uid 10001 --ingroup docuvault --home /app docuvault

COPY --chown=docuvault:docuvault alembic.ini ./
COPY --chown=docuvault:docuvault alembic ./alembic
COPY --chown=docuvault:docuvault app ./app
RUN python -m app.scripts.bootstrap_admin --help > /dev/null

USER 10001:10001

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
