# DB 1.3.3b — production API acceptance

Run DB Digest API Acceptance on main after the digest RPC has been deployed and
operator SQL has checked all current chunks and service-only grants.
The workflow reads one current sealed report via the existing raw reader,
checks byte count/full SHA-256/research boundary, compares every raw chunk
against the new API digest response, checks manifest stability and verifies
out-of-range rejection. It does not publish, rebuild, archive or change data.
The one-time raw read incurs roughly one report worth of logical egress (up to
64 MB plus overhead). No private values, UUIDs, digests or report artifacts
are published. Do not schedule the audit or repeat it unnecessarily.

Expected final marker: DB_DIGEST_API_PARITY_PASS. This is not a metered
egress measurement or full numeric model replay. Only after this gate passes
may an operator separately approve setting DB_CHUNK_DIGEST_READBACK_ENABLED
to true. Preserve raw readers for actual research and independent recovery.
The shared concurrency group coordinates cooperating publishers only;
the before/after manifest check fails closed on concurrent publication.
