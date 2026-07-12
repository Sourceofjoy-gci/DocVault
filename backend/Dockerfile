FROM python:3.11.15-slim@sha256:e031123e3d85762b141ad1cbc56452ba69c6e722ebf2f042cc0dc86c47c0d8b3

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
    && addgroup --system --gid 10001 docuvault \
    && adduser --system --uid 10001 --ingroup docuvault --home /app docuvault

COPY --chown=docuvault:docuvault alembic.ini ./
COPY --chown=docuvault:docuvault alembic ./alembic
COPY --chown=docuvault:docuvault app ./app

USER 10001:10001

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
