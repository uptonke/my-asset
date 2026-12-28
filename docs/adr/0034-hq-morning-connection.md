# ADR 0034 — Connect morning summaries from either entry

2026-12-28 · Proposed · Base 0c7b16acdf94458a7c5ba2ef0c15cd00f4f7724d

Direct HQ visitors previously saw only local file controls. Extend ADR 0031 while preserving the owner RPC, summary schema and HQ network isolation.

A normal click on the signed-in, hydrated Terminal HQ link opens the office with a fresh morning channel. The separate HQ morning button opens the department. One Terminal shares with one HQ at a time. Opening a new connection stops the old one. Signed-out and modified clicks retain the plain link.

A direct HQ visitor explicitly opens Terminal from the macro panel. Terminal checks its opener's origin and sibling HQ pathname, drops window.opener and checks the saved target again after login and hydration. Only the generated channel name goes to that window via origin-scoped postMessage. HQ checks the exact window, origin and key format during a two-minute pairing window. No shared discovery bus, stored key or forwarded credentials. All same-origin application scripts are trusted. A blocked popup or isolated browsing context may require the existing Terminal entry.

CI exercises binding, rejection, logout, synthetic connection, disconnection and local replay. Real owner login remains a separate check. Revert both frontend changes together to restore the original entry points. No SQL, schedule or Muse change.
