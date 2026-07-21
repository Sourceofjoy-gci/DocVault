# Application artifact promotion

The release workflow builds the backend and frontend once. API and Celery share the backend artifact. A candidate is publishable only after image inspection, SBOM generation, and both strict Trivy scans pass.

For a branch push or manual workflow run, the workflow publishes commit-SHA tags to GHCR and then asks the registry for the pushed manifest digests. The retained `production-image-evidence` artifact contains:

- `release-digests.json`: candidate commit and canonical backend/frontend `ghcr.io/...@sha256:...` references;
- `staging.env` and `production.env`: independently consumable promotion inputs containing those exact references;
- `staging-compose.json` and `production-compose.json`: the production Compose model rendered from each environment input;
- image inspection, SBOM, vulnerability scan, and build evidence.

Deploy with the base configuration plus the production overlay:

```sh
docker compose --env-file staging.env \
  -f docker-compose.yml -f docker-compose.production.yml up -d
```

Use `production.env` for production only after staging approval. The overlay requires digest references, removes local application builds, and uses the same backend reference for API and Celery. Never replace a digest with a tag during promotion.

Before production approval, verify the independently rendered configurations:

```sh
python .github/scripts/verify_promotion_refs.py \
  --staging-env staging.env \
  --staging-config staging-compose.json \
  --production-env production.env \
  --production-config production-compose.json
```

The verifier fails for mutable tags, an API/worker mismatch, an environment-to-rendered-configuration mismatch, a production-local build, or staging/production drift. Promotion must use the retained files from one successful candidate workflow; do not reconstruct digest references from tags.

Local development remains build-based:

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```
