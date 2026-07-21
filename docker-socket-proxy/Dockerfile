FROM tecnativa/docker-socket-proxy:master@sha256:52eb3a947552f93093083d7225858bdf000165bf6eac0e77a71af24890291c0b

ARG VERSION=dev
ARG REVISION=unknown
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.title="DocuVault Docker socket proxy" \
      org.opencontainers.image.description="Security-patched Docker API proxy for DocuVault ingress discovery" \
      org.opencontainers.image.version="$VERSION" \
      org.opencontainers.image.revision="$REVISION" \
      org.opencontainers.image.created="$BUILD_DATE" \
      org.opencontainers.image.source="https://github.com/Sourceofjoy-gci/DocVault"

RUN apk upgrade --no-cache
