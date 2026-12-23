# TWSE 14-Day Public Data Pipeline Pilot — Frozen Protocol & Day-1 Record

- **Status:** `ACTIVE_DAY_1_RECORDED` (manual/deterministic public fetch only; zero LLM / paid API / schedule changes)
- **Pilot window:** `2026-12-23` (Wed) through `2027-01-05` (Tue) — **14 consecutive calendar days** (crosses 2026 → 2027 New Year)
- **Target collection time:** `Asia/Taipei` `18:00` daily (after TWSE `13:30` close and FMTQIK publication; **Day-1 collected early at `2026-12-23T16:19:04+08:00` (`08:19:04Z`) after close and verified published**)
- **Governing ADR:** [ADR 0016](../adr/0016-aos-skill-first-boundaries.md) (explicitly separated from the real AI model pilot)
- **Paid API / LLM calls:** `0` (`\$0` incremental cost)

> [!IMPORTANT]
> Passing this 14-day deterministic public data pipeline pilot validates operational reliability of TWSE data fetching, calendar classification, and `AOS_RUN_EVENT_V1` SHA-256 verification **only**. It grants **zero** authorization for paid AI models (`1.1.0b`), private portfolio data (`1.2.0`), production deployment, or schedule automation.

## 1. Frozen Sources & Official Calendar Pins

| Source ID | URL Pattern | Snapshot File | SHA-256 Pin |
|---|---|---|---|
| `TWSE_FMTQIK` | `https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date=YYYYMMDD&response=json` | Daily fetch per trading day | Per-run `response_sha256` |
| `TWSE_HOLIDAY_SCHEDULE` (2026) | `https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date=20260101` | [twse_calendar_2026.json](../../fixtures/aos_public_monitor/twse_calendar_2026.json) | `7fefe785ea7155a5004a2eb74486ad865ea5c4b5f02ee0cffbbdacb1ca2ea390` |
| `TWSE_HOLIDAY_SCHEDULE` (2027) | `https://www.twse.com.tw/rwd/zh/holidaySchedule/holidaySchedule?response=json&date=20270101` | [twse_calendar_2027.json](../../fixtures/aos_public_monitor/twse_calendar_2027.json) | `5e534be7086049d6cfaa8ea949f32265cc8c58d4745571569d734059c7d038c8` |

## 2. Frozen Pass Rules

- **Denominator `N`:** Actual scheduled trading days in `2026-12-23`..`2027-01-05` = **`8`** (`6` official closed days: `2026-12-25`, `2026-12-26`, `2026-12-27`, `2027-01-01`, `2027-01-02`, `2027-01-03`).
- **Success threshold:** Verified `COMPLETED` trading days `>= ceil(0.8 × 8) = 7` (missed or unverifiable trading days remain in denominator `N`).
- **Closure days:** Recorded with official calendar evidence as `NO_PUBLICATION` / `MARKET_CLOSED`. Unknown/ambiguous calendar status is **never** assumed closed (`CALENDAR_UNVERIFIED`).
- **Operational limits:** Manual intervention `<= 2` days; total maintenance `<= 60` minutes.
- **Verification:** Every run must pass `python3 -m aos.public_monitor verify <run_dir> <events_sha256>` against its independently retained `pins/<run_id>.sha256`.

## 3. 14-Day Schedule & Evidence Log

| Day # | `market_date` (Taipei) | Weekday | Expected Classification | Basis | Status | `run_id` / `events_sha256` / TAIEX Close |
|---:|---|---|---|---|---|---|
| 1 | `2026-12-23` | Wed | Trading day (`PUBLISHED`) | Regular trading day | **`COMPLETED`** | `b3d79a00-fbbf-42e3-ab40-fda9d2765e9d` / `d4b1f357a3dc12322906205252f41a54f858199ed6a7813e99d70e5d1fb83c61` / **37,271.13 點** (`response_sha256`: `d6ec5275371dbd1df1b9f0106113b940db26985643e766ff0ce0830a8edb6ca2`) |
| 2 | `2026-12-24` | Thu | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |
| 3 | `2026-12-25` | Fri | Closed (`MARKET_CLOSED`) | 2026 official calendar: 行憲紀念日 (`依規定放假1日。`) | `PENDING` | — |
| 4 | `2026-12-26` | Sat | Closed (`MARKET_CLOSED`) | Regular weekend (verified against 2026 calendar) | `PENDING` | — |
| 5 | `2026-12-27` | Sun | Closed (`MARKET_CLOSED`) | Regular weekend (verified against 2026 calendar) | `PENDING` | — |
| 6 | `2026-12-28` | Mon | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |
| 7 | `2026-12-29` | Tue | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |
| 8 | `2026-12-30` | Wed | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |
| 9 | `2026-12-31` | Thu | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |
| 10 | `2027-01-01` | Fri | Closed (`MARKET_CLOSED`) | 2027 official calendar: 中華民國開國紀念日 (`依規定放假1日。`) | `PENDING` | — |
| 11 | `2027-01-02` | Sat | Closed (`MARKET_CLOSED`) | Regular weekend (verified against 2027 calendar) | `PENDING` | — |
| 12 | `2027-01-03` | Sun | Closed (`MARKET_CLOSED`) | Regular weekend (verified against 2027 calendar) | `PENDING` | — |
| 13 | `2027-01-04` | Mon | Trading day (`PUBLISHED`) | 2027 official calendar: 國曆新年開始交易日 | `PENDING` | — |
| 14 | `2027-01-05` | Tue | Trading day (`PUBLISHED`) | Regular trading day | `PENDING` | — |

## 4. Real-world Calendar Fix Included

Testing PR-B against the real 2026 and 2027 official TWSE `holidaySchedule` responses revealed **11 make-up holiday rows** omitting `依規定` (e.g., `2026-02-27`: `和平紀念日為2月28日適逢星期六，於2月27日（星期五）補假。`, `2027-12-31`: `於116年12月31日（星期五）補假1日。`). `aos/public_monitor.py` `_CALENDAR_OFFICIAL_CLOSURE` was extended to recognize `於(?:[0-9]{2,3}年)?[0-9]{1,2}月[0-9]{1,2}日(?:（星期[一二三四五六日]）)?補假` without weakening any open-trading or contradiction fail-closed guard.

## 5. Stop / Rollback & Manual Execution Commands

- Daily manual fetch (trading day):
  ```sh
  python3 -m aos.public_monitor fetch index YYYY-MM-DD examples/aos_public_monitor/twse-14d-pilot-20261223
  ```
- Daily manual fetch (closed day, using corresponding year calendar):
  ```sh
  python3 -m aos.public_monitor fetch calendar YYYY-MM-DD examples/aos_public_monitor/twse-14d-pilot-20261223
  ```
- Verify any run:
  ```sh
  python3 -m aos.public_monitor verify <run_directory> <events_sha256>
  ```
- No GitHub Actions Cron or production schedule is added or modified. Stop anytime by ceasing manual runs; preserve all delivered run directories and `pins/<run_id>.sha256`.
