# Production Security Assurance

## Review identity

- Review type: repository-wide Codex Security scan and remediation review.
- Scanned revision: `15da825b7526344f527b1171c21d7feb280dec61`.
- Scan ID: `15da825b7526344f527b1171c21d7feb280dec61_20260713T173101Z`.
- Coverage: complete; 53 deep-review rows closed, 30 deduplicated candidates dispositioned, and 24 reportable findings validated.
- Original severity mix: 2 high, 19 medium, and 3 low.
- Remediation policy: every reportable finding is release-blocking until its regression control and applicable production gate pass on the release commit.

The sealed scan bundle is retained outside the repository working tree under the
local Codex security evidence store. The canonical bundle contains
`scan-manifest.json`, `findings.json`, `coverage.json`, `report.md`, candidate
receipts, proof-of-concept fixtures, and the structural hardening portfolio.

## Finding closure register

| Finding | Closure control |
|---|---|
| API-token scope bypass | Request method/path scope policy is enforced centrally before user authorization. |
| API-token self-escalation | Delegated scopes and expiry must be a subset of the parent API token. |
| Breadcrumb ancestor disclosure | Every breadcrumb object is individually viewer-authorized before serialization. |
| System administrator estate access | Technical administration and estate data-plane roles are separated across route dependencies and conditional global/group/workspace policies; stale grants are removed by migration `027`. |
| Resumable upload quota bypass | Active sessions reserve their full declared size, exact chunk geometry prevents over-staging, completion atomically swaps reserved bytes for version bytes, and stale sessions expire after 24 hours. |
| Retention policy tenant bypass | Retention categories are filtered and assigned only within the file workspace or globally. |
| Traefik Docker socket exposure | Traefik uses an internal least-privilege socket proxy and never mounts the daemon socket. |
| Resumable upload geometry exhaustion | Chunk count, chunk size, total size, and geometry consistency are bounded. |
| Public upload limit race | Capability state is row-locked and revalidated in the upload transaction. |
| Refresh-token bearer confusion | Access and refresh decoders enforce the JWT purpose claim. |
| Legal-hold version pruning | Active holds block version deletion under a locked governance transition. |
| ZIP expansion quota bypass | Quota admission uses validated expanded bytes, not compressed archive size. |
| Mutable release actions | Every workflow action is pinned to an authoritative immutable commit SHA. |
| Fail-open malware scanning | Production requires ClamAV; INSTREAM scanning persists clean/infected/error verdicts, quarantines failures, exposes scan errors for review, and a scheduled reconciler re-dispatches stale work using claim timestamps so superseded workers cannot finalize. |
| Public upload quota bypass | Anonymous uploads use the same locked global/workspace quota boundary. |
| Unbounded sync feed | Sync changes use bounded compound `(revision, created_at, id)` cursor pagination so equal-revision events cannot be skipped. |
| Editor quarantine bypass | General lifecycle transitions cannot release quarantine; only the security workflow may do so. |
| Unbounded search fallback | PostgreSQL fallback bounds candidate rows before application authorization and pagination. |
| Version storage quota bypass | Quotas sum all retained `FileVersion` objects and check new versions before storage. |
| Duplicate OCR amplification | Active OCR jobs are deduplicated in the API and by migration `028`; only workers may transition state, claims are row-locked and lease-owned, and processing is size-bounded and scan-gated. |
| Legal-hold lifecycle disposal | File, folder, disposition, quarantine, and lifecycle destruction lock target records in stable order and reject active holds in the same transaction. |
| Audit CSV formula injection | Formula-like cells are emitted as spreadsheet-safe text. |
| Access-control CSV formula injection | The shared spreadsheet-safe serializer covers RBAC exports. |
| Abuse-limit bucket growth | Expired client buckets are evicted and total in-process bucket state is capped. |

## CI assurance

The `Release gates` workflow now blocks release on:

- backend and frontend tests;
- a single migration head and empty-database migration;
- rendered production Compose policy;
- CodeQL SAST with an explicit release-blocking SARIF warning/error policy;
- Trivy dependency, secret, misconfiguration, and license scanning, rejecting unknown/high/critical policy results;
- HIGH/CRITICAL vulnerability scanning for the backend, frontend, ClamAV, and Docker socket proxy images;
- SPDX SBOM generation for all four production runtime images;
- immutable image build, publication, and staging/production digest parity.

All third-party workflow actions are pinned by commit SHA. Security and build
artifacts are retained for 90 days. The aggregate `Release gate` job requires
every constituent job to succeed.

## Production runtime conditions

Security closure does not authorize deployment by itself. Production must supply
immutable digest references for the application images, ClamAV image, and Docker
socket proxy; mounted credential files; approved TLS hosts; and trusted proxy
CIDRs. `MALWARE_SCAN_REQUIRED=true` is mandatory and the API/worker start only
after production preflight and a healthy scanner. Files remain inaccessible and
ineligible for OCR/indexing until the persisted verdict is `clean`.

Celery Beat is a required production service. It re-dispatches malware scans
left pending by broker/scanner outages every five minutes and expires inactive
resumable upload sessions after 24 hours so their reserved quota and staged
objects are reclaimed. It also re-dispatches queued OCR work and requeues OCR
jobs whose 30-minute worker lease has expired.

The approved harmless EICAR signature is used only for scanner verification.
Operational staging evidence must retain the infected verdict, quarantine audit,
access denial, alert, and authorized disposition result for the exact release
candidate.
