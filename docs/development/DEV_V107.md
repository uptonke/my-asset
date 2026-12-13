# DEV 1.0.7 — Security & Release Governance

Status: candidate; fresh PR CI and manual publisher acceptance pending. Baseline b2cc8b4239888e9d846061beb3afa51f1c54dcb3.

## Scope

- Add security-review and release-governance skills, public-data policy and PR template. Original project-specific rules informed by [ECC](https://github.com/affaan-m/ECC) and [Superpowers](https://github.com/obra/superpowers); no external plugin or hooks installed.
- [Validation Gate](../../.github/workflows/validation-gate.yml.yml) and [Architecture Audit](../../.github/workflows/repo-architecture-audit.yml.yml): read-only computation with nonpersistent credentials; successful-run report artifacts contain only named generated public audit reports. Preserve artifact names; remove unrelated schemas, docs and manifest from artifacts. No automatic PR publication.
- Separate write job runs only after successful upstream job, on manual dispatch from main. Checkout exact target; abort on stale main; use non-force push. No write token in report generation job. Publication stages only two validation reports or sixteen architecture/validation reports; no source, schema, docs, cache or workflow mutations. The original cleanup side effect is deferred to a reviewed DEV 1.0.10 PR.
- [Staging helper](../../scripts/dev_report_publish_v107.py) checks clean checkout, exact artifact file set, tracked destinations, symlinks, UTF-8/JSON, successful validation summary and staged path allowlist. No network or release authorization in helper. Existing audit builders and report content are unchanged.
- [Offline tests](../../tests/test_dev_report_publish_v107.py) use disposable Git repos and narrow workflow source guards. Integrated into Validation Gate. The helper is not a content secret scanner, artifact authenticity proof or full workflow analyzer.

## Acceptance and rollback

Run `python -m unittest discover -s tests -p test_dev_report_publish_v107.py` and relevant PR CI. Confirm read-only PR job and skipped publish job. Manual publication is a separate live operation: after owner authorization, dispatch from main, verify correct run/target, generated artifact, actual commit restricted to allowlisted report paths and no unrelated changes. A stale-target abort is expected; do not automatically retry or force-push. Manual publisher not exercised merely to obtain green CI.

Revert PR if needed; note reverting reintroduces previous broader workflow permissions. No database, provider, financial calculation, source/runtime, schedule, backup policy, repository visibility, branch protection or frozen protocol changes. Other workflows and full secret scanning remain outside this slice. Existing public backups are intentional under current policy; exposure scope is not independently audited.

Next: DEV 1.0.8–1.0.9 development memory and skill enforcement.
