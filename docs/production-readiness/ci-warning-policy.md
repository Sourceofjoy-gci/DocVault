# CI warning and test-result policy

## Release-blocking conditions

The `Release gate` GitHub check is mandatory for pull requests and release
candidates. Repository administrators must configure branch protection to require
this check before merge. The gate fails when any backend or frontend test fails,
TypeScript compilation or the production frontend build fails, the migration graph
does not contain exactly the expected `024_add_business_rbac` head, Compose is
invalid, or an application image cannot be built from scratch.

Skipped tests are release-blocking unless their exact JUnit identity is allowlisted
in the workflow. The only approved skip is `test_upload`, a manual debug script
outside the automated backend suite. Removing it from collection or adding another
skip fails the validator, forcing review of the changed test inventory.

New `RuntimeWarning`, `ResourceWarning`, `ImportWarning`, `BytesWarning`, unhandled
thread/async exception, or unknown pytest marker warnings are release-blocking.
They must be fixed or recorded here with an owner and an expiry before a release
candidate can be approved. Security and dependency scanner warnings are governed
by Gate G2 and may not be waived through this policy.

## Existing warning debt

The 2026-07-12 baseline emitted 3,533 warnings, predominantly SQLAlchemy mapper
and Python UTC/deprecation warnings. These existing SQLAlchemy and deprecation
categories are temporarily non-blocking because making them errors would prevent
the first CI baseline from being established. The complete pytest log and coverage
XML are retained for 90 days on every run so the count and categories remain
reviewable.

Engineering must reduce this baseline rather than add to it. Each release record
must compare its warning total with the prior approved candidate. Any increase
requires a named engineering owner, written rationale, remediation issue, and
expiry; otherwise it blocks release approval. The target is zero warnings, after
which CI will promote all warnings to errors.

## Evidence retention

GitHub Actions retains backend JUnit, coverage, warning/test logs; frontend JUnit,
test, TypeScript and build logs plus the built `dist`; migration output; Compose
validation output; and image-build logs for 90 days. The successful workflow URL
for the immutable candidate must be linked in the release record before approval.

## Dependency lock maintenance

Backend CI dependencies are compiled from `backend/requirements-ci.in` with
Python 3.11.15 and pip-tools 7.5.2. Generate the lock in Linux, matching the
GitHub runner; platform-conditional packages such as `uvloop` are otherwise
omitted when the lock is generated on Windows.

```sh
docker run --rm \
  --mount "type=bind,src=$(pwd)/backend,dst=/app" \
  --workdir /app python:3.11.15-slim sh -c \
  'python -m pip install pip-tools==7.5.2 && \
   python -m piptools compile --generate-hashes --resolver=backtracking \
     --output-file=requirements.lock requirements-ci.in'
```

Review and commit both the input and generated lock together. CI uses
`pip install --require-hashes` and fails if any dependency or hash is absent.
Validate the generated lock in the same Linux image before committing it.
