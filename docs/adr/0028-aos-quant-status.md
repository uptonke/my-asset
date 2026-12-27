# ADR 0028 — Opt-in quant research status in HQ

Proposed · Base 22bcf4a10074a96f65c196e5e1c0e4a6aacb2869

ECON and Monte Carlo run in separate private publication workflows. The authenticated Terminal already holds the current report and may load its matching detail on demand. Publishing a status file to Pages would expose private activity. HQ has no network permission or authenticated report reader.

An explicit Terminal action opens a separate HQ tab without an opener. A random channel name in the fragment is removed at startup. BroadcastChannel is same-origin local transport, with no identity or approval authority. The Terminal checks the signed-in context, report binding and research permissions before responding. The fixed AOS_QUANT_STATUS_V1 projection carries only version, send time, base and MC timestamps in milliseconds and enumerated GMM, alignment, factor, ACF and MC states. No identifiers, arbitrary text, estimates or account data are sent or persisted.

The department shows the last loaded publication and diagnostic flags. Live connectivity supplies no evidence of a running model or individual work. Freshness is evaluated separately for each publication. Report replacement ends the session. A new share requires another explicit action.

See [stage L](../development/HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) for limits, verification and rollback.
