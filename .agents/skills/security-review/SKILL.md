---
name: security-review
description: Review repository, CI, credential, public-data and privilege boundaries before changing my-asset.
---

# Security review

Use [repository instructions](../../../AGENTS.md), [SECURITY.md](../../../SECURITY.md) and the relevant module contract. Classify trust boundaries: untrusted PR/input, trusted main, CI token, owner browser, service role, public Git history, private DB and provider.

Default to read-only CI and nonpersistent checkout credentials. Split necessary write actions into a separate trusted job with narrowly scoped permissions, explicit event/ref checks and an exact output allowlist. Do not execute untrusted PR code with secrets or write authority. Verify stale head and non-force push behavior; fail closed on unexpected inputs.

Review new payloads, logs, artifacts and commit paths for secrets and private portfolio information. Existing owner-approved plaintext backup scope is a separate policy, not a blanket exemption. Use synthetic fixtures and redacted evidence; no live destructive test. If a possible exposure is found, report privately where possible without repeating values. Do not remove Git history, rotate keys or change backup settings without authorization.

Check least privilege, role/owner isolation, data validation, dependencies, provider calls and rollback. Record scope and limitations. This skill is informed by [ECC](https://github.com/affaan-m/ECC); it does not install or run AgentShield or claim a complete security scan.
