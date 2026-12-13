# ADR 0001: Repository development foundation

Date: 2026-12-13
Status: Proposed (pending review and merge)
Baseline: 895f209bf09972067c9824a3adca005fccb717b5

## Context

Development spans browser code, financial calculations, CI, database migrations, report publishing and research governance. Existing detailed module documents are valuable but there was no root AGENTS.md or shared glossary at the baseline.

## Decision

Introduce repository-level contributor guidance, a curated entry-point index, shared domain terms, and append-only decision records. Preserve existing module contracts and operating permissions. Use lightweight, project-specific documentation before adding executable skill enforcement.

Alternatives: retain conversation-only conventions; install full external skill suites; adopt a new runtime agent framework. These either leave repeatability gaps or introduce unnecessary dependencies and permissions. No external hooks or plugins installed by this change.

## Consequences and verification

Documentation may drift or be ignored by a client; maintain links against current code and do not claim automatic enforcement. Later DEV changes may add tests or CI, separately reviewed. Verify that the diff contains only the intended docs and internal links resolve; existing CI is separate evidence. No runtime, data, schema, schedule or deployment change. Revert this docs-only commit if necessary.
