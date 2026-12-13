# Security and public-data boundaries

This repository is public. Never publish credentials, service-role keys, private report payloads, raw private logs or personal conversation transcripts. Existing owner-selected plaintext portfolio backups have a narrowly defined projection in [backup.py](backup.py) and a separately reviewed [backup workflow](.github/workflows/weekly_backup.yml.yml); public Git history is not private storage. This policy does not change their configuration or authorize further disclosure.

Report suspected exposure or authorization defects through an existing private owner communication channel, using redacted reproduction and exact commit/path. Do not post secret values or private data in a public issue. No dedicated security-report inbox is established here; if no private channel is available, request one before transmitting sensitive evidence.

Use [security review](.agents/skills/security-review/SKILL.md) for changes involving auth, secrets, public artifacts, providers or workflow permissions. Use disposable fixtures for destructive tests. Live migrations, secret rotation, schedule changes, backup policy, repository visibility and history rewriting require separate owner authorization. No claim of a comprehensive security audit, credential scan or branch protection verification.

See [DEV 1.0.7](docs/development/DEV_V107.md) for the specific report-publication safeguards.
