# ADR 0020 — Local owner grants for HQ

2026-12-26 · Proposed · Base 4ff8bcbddeb9b95c1d50b15d3d4e929381504933

## Context

HQ blocks network connections. Simulated decisions and public monitor evidence carry no private authority. A display-only mock cannot demonstrate persistent revocation. A hosted identity and grant service would require a separate deployment decision.

## Decision

Use an owner-only POSIX directory and SQLite for local permission metadata. The owner selects a fresh command subdirectory in a trusted local HQ. Every command binds a portfolio alias, short expiry and rotating nonce. A newer session supersedes the previous one for that portfolio. The OS account and programs with access to the mailbox are trusted. Do not share that directory. Same-account compromise, malicious HQ code and hosted authentication are outside this trust boundary.

Future trusted workers must call OwnerSession.authorized for every scheduling and read operation with the original grant ID and exact scope. Keep the synchronous callback short and limited to that operation. Never defer work inside the callback or use cached results as authority. A database error denies the operation. The transaction serializes checks with revocation, so an in-flight read can finish before suspension. A committed suspension survives interruption. Regranting replaces the old ID.

## Evidence and reversal

[Acceptance and operation](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) cover the local service and browser adapter. CI evidence is pending. Actual portfolio readers, schedulers, hosted authentication and external transfer are excluded. To roll back, revoke outstanding scopes and verify the result, stop the service and revert the change. Preserve the local database. No hosted schema migration or deployment is required.
