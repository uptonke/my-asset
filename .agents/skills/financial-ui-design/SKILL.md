---
name: financial-ui-design
description: Design and review analytical workspaces and financial UI while preserving canonical data, workflows, accessibility and security boundaries.
---

# Financial UI design

Read [AGENTS.md](../../../AGENTS.md), [design contract](../../../DESIGN.md), [Research OS checkpoint](../../../docs/development/UI_RESEARCH_OS_HANDOFF.md), actual module contracts and relevant tests. Revalidate current main and open PRs. Use requirements review, architecture review, financial TDD, security review and verification before completion.

1. Identify the task, authorized destinations, source data and existing action handlers. Prefer task-oriented analytical workspaces over decorative dashboard changes.
2. Establish identical synthetic before/after fixtures. Audit rendered desktop and mobile, keyboard operation, clipping, chart labels, states and request counts. Distinguish source hypotheses from rendered defects. Do not claim a native design audit or assign scores without its required evidence.
3. Use restrained visual vocabulary, readable tabular numerals, explicit status labels and compatible date selection. Never equate missing with zero, rescale or rebase financial results for aesthetics, or mix observation dates and report vintages.
4. Migrate presentation incrementally behind existing handlers and authorization; preserve deep links, lazy loading, exports, confirmations, recovery and disabled states. Search may navigate only; no new privileged command. Avoid additional dependencies or background requests.
5. Use existing canonical source and builders. Review actual diff; compare equivalent fixtures for values, dates, units, source, actions and request counts. Verify keyboard focus, responsive behavior and visual evidence, not just screenshot hashes. Report unexecuted checks and rollback.

Design reference: [Impeccable, pinned guidance](https://github.com/pbakaus/impeccable/tree/41a6f566f600a2519f80bb26ae4c17b4ce04693e) (Operate and Read concepts). This is an independently authored repository checklist, not the upstream skill or a native installation. No CLI, binary, hook, detector, network service or Hallmark integration is authorized by it.

Wait-state reference: [Libraries.dev, pinned guidance](https://github.com/Jakubantalik/Libraries.dev/tree/3ea7a872c6d1e4ce0176c52925307891dde8d855) (motion-threshold discipline only). Do not install React packages, copy upstream UI code, execute external skill installers, or include Model License v1.8 artifacts in this public repository. Policy: `<2s` waits show no decorative motion; `>=2s` waits prefer real stage text plus elapsed seconds (never a spinner bound to empty data or a blocking main-thread calculation); do not stack indicators across simultaneous busy flags. Gate any future decorative motion on a unified task-state contract (`queued` / `running` / `failed` / `cancelled` / `elapsed`).

