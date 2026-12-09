# UI acceptance v4.6.8

Real Chromium on desktop (1440 × 900) and mobile (390 × 844). All private reports are synthetic; Supabase, CDN scripts and repository data requests are intercepted in the browser. No credentials or live accounts; no production writes. Financial checks cover published display values and existing pure financial helper regression tests, not full private report recomputation. Screenshots and changed-pixel reports are review evidence, not an automatic visual approval. Base and candidate use identical fixture, browser and viewport. No screenshot golden is silently refreshed. Changes require visual review; a green workflow alone is not production acceptance. Required-check branch protection must be configured separately if desired.

Both base and candidate use the same pinned Chart.js 4.5.1 and matrix 2.0.1 (the latter declares Chart.js >=3). The old base CDN URL is intercepted and normalized to this compatible pair for layout comparison; this is not a reproduction of its original CDN dependency set. No --force or --legacy-peer-deps is used.

CI pins Ubuntu 24.04 because Playwright 1.56.1 cannot install Chromium dependencies on Ubuntu 26.04. Keep runner and Playwright support aligned; do not bypass browser installation or acceptance assertions.

## v4.6.10 navigation
Four groups and 13 destinations on candidate; 12 on legacy baseline. Test all destinations on both viewport sizes and retain 12 shared screenshots. ECON screenshots are added evidence, not compared against a nonexistent old page. Synthetic split-report error/retry path asserts zero eager ECON RPCs and one request on first entry; successful real private report rendering remains a separate acceptance item. Existing ECON content and governance remain unchanged.

### AGENT workspace navigation
Candidate pages with `#research-agent` exercise desktop sidebar and mobile select, unique CRO panel instance, all four visible sections, RCTL legacy sandbox separation and shortcut, no-save draft preservation, mobile overflow and synthetic screenshots. Base runs without AGENT skip these assertions. The existing comparator permits the complete new desktop/mobile AGENT screenshot pair. No production requests or data writes are used.
