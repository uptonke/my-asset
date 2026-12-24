# AOS 研究執行與評測交接

## 已完成與目前狀態

| 項目 | 狀態 |
|---|---|
| AOS 1.0.0 | 已發布離線研究預覽。既有單 Agent 執行器可驗證計畫、時間點資料、工具預算與證據回執。 |
| CIO／CRO 雙 Agent | 離線原型。兩個角色使用同一份合成快照，各自執行已核對的規劃回應，共用呼叫預算。任一角色缺少必要證據或共用證據衝突時，整份報告停止出具數值。 |
| 單／雙 Agent 對照 | 兩組使用同題、同資料與相同預算上限，每組最多 2 次工具呼叫。六個合成案例均符合預期，各回答 2 題、停止出具數值 4 題。這組題目可驗證流程行為，研究品質的差異仍待比較。 |
| 公開監控簡報、JSONL 與 HQ 接入 | 契約已整理，執行器、讀取器與第一位 LIVE 成員接入待做。 |

離線評測實際呼叫本機證據重播工具，付費模型呼叫次數為 0。無效計畫案例中，單 Agent 實際執行 0 次工具；雙 Agent 的 CIO 執行 1 次 NAV 查詢，CRO 執行 0 次，最後仍停止出具數值。實際執行次數由本機執行器追蹤確認。評測輸出的 `tool_calls_reserved` 表示受理的工具預留量。

**已知問題**　目前逐角色驗證並執行，後續角色的計畫若被拒，先前查詢可能已完成。後續修正採兩份計畫先通過預檢，再啟動工具。回歸條件為任一計畫無效時實際工具執行 0 次，兩份有效計畫仍能完成。

來源：[離線預覽](AOS_V100_RELEASE.md) · [單 Agent](AOS_SINGLE_AGENT_V050.md) · [雙 Agent](../../aos/dual_research_agent.py) · [對照評測](../../aos/dual_benchmark.py)

## 分支與驗證

原始分支 `feat/aos-dual-agent-offline` 的基底是 `6b5414d52fcc53421b2acba46cbddbe3b30bc4c5`。交付分支 `feat/aos-dual-agent-handoff` 以 `684fc0e0ddc2391bef57ac59500050dff7b03bb4` 為固定基底，兩個基底相差 7 個主分支提交。交付分支最終 SHA 由 PR 說明或外部交付 manifest 提供。

| 內容 | 原始提交 | 重套後提交 |
|---|---|---|
| CIO／CRO 原型 | `48ff9c05b4daaef5e6ec229a3a087e39be130bf0` | `3f7e046986879da94ff6c757c9ba2a9f200dbe7c` |
| 對照評測 | `f2ead4982fb323834338e5dd7a15a8963d6d5598` | `20dc4710234e5fed1dc3f0b3f6cf7c331c38aea0` |

在重套後提交 `20dc4710234e5fed1dc3f0b3f6cf7c331c38aea0` 本機重跑，149 項 AOS Python 測試、以下兩組 Node.js 回歸及評測命令皆成功。這是本機證據，接手者可從儲存庫根目錄重跑。PR 的 CI 結論另見 GitHub 檢查。

```sh
python3 -m unittest discover -s tests -p 'test_aos_*.py'
node tests/test_aos_quant_adapters_v021.mjs
node tests/test_aos_release_gate_v100.mjs
python3 -m aos.dual_benchmark
```

## Gemini 正式環境與驗收界線

2026-12-14 正式 Supabase 已套用經審查的 SQL，遷移紀錄為 `aos_gemini_probe_v110b71_upgrade`。Edge `aos-gemini-planner-v110b` 的 diagnostic-only v3 已部署，JWT 驗證開啟。持有人後續在 Dashboard 讀回 `enabled=false`、`configured_enabled=false`、`live_call_allowed=false`。保留診斷入口與停用旗標。禁止重跑遷移、retag V100，或用舊 gateway 回復升級後的環境。已安裝的 SQL 或權限若需回復，須另經審查與授權。 [V110B7 正式變更](AOS_GEMINI_HARDENING_V110B7.md#hosted-sql-upgrade-and-diagnostic-only-deployment--2026-12-14)

| 日期與來源 | 判定與範圍 |
|---|---|
| 2026-12-14，PR 292 的文件開頭 | `Diagnostic PASS_WITH_CONDITIONS only`。審查對象為 PR 290 的 merge `17680f9686b99d580cf84c7965aea52ed90c8344`。 |
| 2026-12-14，PR 293，B.7.1 | `Offline/diagnostic CONDITIONAL_GO`。 |
| 2026-12-14，Owner runtime acceptance checkpoint | `bounded owner diagnostic runtime PASS for observed cases`。證據來自持有人 Dashboard 操作的去識別化結果，仍待獨立 HTTP 重放。嚴格無憑證匿名測試與有效非持有人 JWT 拒絕仍為 `PENDING`。 |

整體正式環境與供應商准入維持 `PENDING/NO_GO`。付費 provider、billing settlement 與 private data 各自維持 `NO_GO`。 [V110B7 分項判定](AOS_GEMINI_HARDENING_V110B7.md)

## 下一個交付與 HQ 事件契約

先交付一個可手動觸發的公開監控任務，產出公開簡報、來源回應及 JSONL。先測試紀錄讀取和回放，再接入 HQ 的第一位 LIVE 成員。核准狀態等執行端產出可驗證的核准事件後接入。以下是待實作契約。

### AOS_RUN_EVENT_V1

每行是單一 UTF-8 JSON 物件。共同欄位每筆必備。表內的事件欄位按事件類型必備，值可空的情況見各列。

| 欄位 | 規則 |
|---|---|
| `schema_version`、`run_id`、`seq` | 版本為 `AOS_RUN_EVENT_V1`。每次執行有獨立 ID，同一 run 的序號由 1 起連續遞增。 |
| `task_id`、`mode`、`occurred_at` | 任務 ID、`REPLAY` 或 `PUBLIC_FETCH`、UTC RFC 3339 時間。公開資料擷取使用 `PUBLIC_FETCH`，付費模型准入沿用 `live_call_allowed`。 |
| `event_type` | `RUN_STARTED`、`SOURCE_CHECKED`、`RUN_COMPLETED`、`RUN_FAILED`。 |
| `SOURCE_CHECKED` | `source_id`、`url`、`market_date`、`checked_at`、`status`、`response_ref`、`response_sha256`、`reason_code`。`market_date` 是 `Asia/Taipei` 的 `YYYY-MM-DD`。`checked_at` 為 UTC RFC 3339。`status` 為 `PUBLISHED`、`NO_PUBLICATION` 或 `UNAVAILABLE`。 |
| `RUN_COMPLETED` | `report_ref`、`report_sha256`、`source_seq`。來源序號指同一 run 的 `SOURCE_CHECKED`。簡報記載相同的 `run_id` 與 `response_sha256`。 |
| `RUN_FAILED` | `reason_code`。若來源不可用，沿用該來源原因碼。 |

各檔案以原始位元組計算小寫十六進位 SHA-256。完整來源回應即使格式無效也要保存並取摘要。未收到完整回應時只將 `response_ref` 與 `response_sha256` 填 `null`。休市使用已保存的官方日曆或公告位元組。引用使用交付目錄內的相對路徑，讀取器拒絕越界路徑。可信執行端另存完整 JSONL 的摘要，回放時同時比對該摘要及附件摘要。摘要證明位元組一致，報告的生成邏輯透過重播測試驗證。

| 狀態或情境 | `reason_code` | 結果 |
|---|---|---|
| `PUBLISHED`，資料通過驗證 | `null` | 簡報成功寫入後記 `RUN_COMPLETED`。 |
| `NO_PUBLICATION`，官方證據確認休市或無排定發布 | `MARKET_CLOSED`／`NO_SCHEDULED_PUBLICATION` | 產出附證據的無新發布簡報後可記 `RUN_COMPLETED`。 |
| `UNAVAILABLE` | `SOURCE_TIMEOUT`／`SOURCE_HTTP_ERROR`／`SOURCE_TRANSPORT_ERROR`／`SOURCE_FORMAT_INVALID`／`SOURCE_DATE_MISMATCH`／`EXPECTED_PUBLICATION_MISSING`／`CALENDAR_UNVERIFIED` | 正常終止時記 `RUN_FAILED`。格式無法驗證歸入 `SOURCE_FORMAT_INVALID`。 |
| 來源可用，簡報生成或寫入失敗 | `REPORT_GENERATION_FAILED`／`REPORT_WRITE_FAILED` | 記 `RUN_FAILED`。 |
| 回放已停止的執行紀錄，但只有開始或末行截斷 | `TERMINAL_EVENT_MISSING` | 讀取器推導 `INTERRUPTED`。 |
| 回放時結構、順序、摘要或附件核對失敗 | `EVENT_LOG_INVALID`／`DIGEST_MISMATCH`／`ARTIFACT_MISSING` | 查驗失敗，畫面標示資料不可驗證。 |

首筆事件為 `RUN_STARTED`。此單一來源任務每次至多一筆 `SOURCE_CHECKED` 與一筆終止事件，終止後不得追加事件。觀測中的未結束 run 顯示執行中，回放已停止的 run 才能推導 `INTERRUPTED`。HQ 接入前覆蓋正常完成、休市、格式錯誤、逾時、截斷、未知版本及附件被替換等案例。

## 試跑、成本與後續評測

1. **固定樣本回放**驗證可重現性。**公開資料管線試跑**連續 14 個曆日，於 `Asia/Taipei` 18:00 擷取臺灣證券交易所當日指數資料。首日前固定日期、來源、欄位、官方交易日曆與合格規則。以實際開市日數 N 為分母，至少達到向上取整的 0.8 × N。10 個開市日須 8 次，9 個須 8 次。開市日漏跑或資料無法驗證均計入分母。休市另記無新發布及官方依據。額外介入最多 2 天、維護最多 60 分鐘。這是小樣本的資料管線運作檢查。 [臺灣證券交易所開休市日期](https://www.twse.com.tw/zh/trading/holiday.html)
2. **真實模型路徑需重新試跑**。先通過供應商准入並取得費用授權，再凍結模型版本、各類 token 上限、官方公開單價及生效日、匯率來源與日期。各類 token 上限乘以對應單價後加總並換匯，推導單次上限，再依核准的嘗試次數與新增基礎設施費鎖定總預算。納入限流、逾時與輸出格式錯誤，實際費用計入失敗及重跑。
3. **雙 Agent 研究效益仍待評測**。使用有鑑別力的題目，在同資料與預算下比較單、雙 Agent 的證據品質、風險發現及成本。現有離線回歸與資料管線試跑分別保留其證據範圍。

## 公開樣本離線執行與查驗

本次獨立分支以 `a63b15b26e1f07e7e30d8c02db3ea29e719f4d19` 為基底。上文記錄 #349 的歷史結果。新版本先用同一套單 Agent 規則預檢 CIO 與 CRO，再開放本機工具執行。任一計畫遭拒時，兩角色均停止，測試直接計數實際 worker 呼叫。

在 repo 根目錄手動執行。輸出是 UTF-8 Markdown 簡報、完整來源回應與 JSONL，每次建立新的 run 目錄。以下兩份輸入是封存的證交所原始回應，執行及驗證只讀本機資料。

```sh
python3 -m aos.public_monitor run published work/aos-runs
python3 -m aos.public_monitor run closed work/aos-runs
```

開市樣本取 FMTQIK 歷史月報的 2025-01-02（民國 114/01/02）一列，收盤 22,832.06 點。月報包含後續日期，這次回放只說明已封存的歷史觀測。休市樣本取 2025-01-01 官方日曆記錄；日曆同時包含開始交易日，故必須核對指定日期與公告文字。樣本日期依 Asia/Taipei；JSONL 的 checked_at 與 occurred_at 使用實際執行時的 UTC。固定輸入與其原始位元組摘要列於 [執行器](../../aos/public_monitor.py)。

本機樣本使用 `REPLAY`。公開擷取入口 `record_public_fetch` 將執行標記為 `PUBLIC_FETCH`，由呼叫端提供只針對固定來源的傳輸函式。測試使用本機回應或逾時替身。跨日排程與正式網路傳輸留待管線試跑。

已提交範例可逐位元組查驗。下列摘要是執行端留存的整份 JSONL 摘要。

```sh
python3 -m aos.public_monitor verify \
  examples/aos_public_monitor/a2ef8724-39dd-4428-bdf6-0f31be28e952 \
  183140f73308a36d907c2725c2eee844b110e9fad70c1cc27e8ec1ad386b8b47
```

新執行請保存標準輸出的 `directory` 與 `events_sha256`。另存的摘要位於輸出根目錄的 `pins/<run_id>.sha256`。交付時從可信執行端獨立傳遞摘要，避免同時信任轉交者提供的紀錄與摘要。驗證會重讀原始來源，核對附件摘要，以原 run_id 重建簡報，再比較位元組。另開新 run 有新的 ID 與時間，同一日期與指數值應可重現。

`verify` 預設查驗已停止的 run；生產者可能仍在執行時加 `--observing`。有可信摘要的未完成事件前綴分別回報 `INTERRUPTED` 或 `RUNNING`。交付後遭截短而與原摘要不符時一律回報 `DIGEST_MISMATCH`。若執行器在寫入 JSONL 與更新獨立摘要之間中斷，需由可信端確認停止並封存實際前綴，查驗端不可自行重設摘要。命令結束碼 0 表示成功完成（含有依據的休市），1 表示已查驗的失敗或尚無終止事件，2 表示查驗失敗。

驗收包括上文四個基線命令及 `python3 -m unittest discover -s tests -p test_aos_public_monitor.py`。後續工作為分支審查、另行規劃 14 日公開資料試跑、HQ 接入與雙 Agent 研究品質評測。此變更只影響離線執行器與驗證；若需回退程式，可 revert 此分支的變更提交並保留已交付的執行紀錄。

## 研究稽核 Agent（離線原型）

從 repo 根目錄執行 `python3 -m aos.research_auditor`，每行輸出一個合成案例的稽核結果。加上 `--case zero_risk` 可查看追蹤誤差為零的案例。CLI 在本機建立原報告與摘要。若已持有報告，呼叫 `audit(report, context=context, expected_sha256=pin)` 時，由可信執行端另行提供原始 ReplayContext 與報告摘要。

本段只支援 fixture-benchmark 的 CIO 淨值（TWD）與 CRO 核准追蹤誤差（%）。稽核使用固定規劃與同一份時間點快照，各角色另有一次離線工具查詢預算。原本單雙 Agent 評測的成本和結果另行計算。

- `REPRODUCED` 表示兩份證據及回執皆與重播一致，包含數值、單位、來源、時間與角色報告摘要。
- `ABSTENTION_RECORDED` 表示原報告停止出具數值，且兩角色的證據清單均為空。此路徑僅檢查停止狀態與披露範圍，停止原因的合理性仍待另評。
- `BLOCKED` 表示輸入、權限、證據或重播有異常。檢查 reason 與 roles_attempted，保留原報告。兩角色全數通過後才輸出回執摘要。

重播沿用既有工具與計算來源，能檢出報告與重播的差異，兩者共用的計算錯誤仍可能重現。研究品質、統計有效性和正式多 Agent 准入各自待驗證。此原型只使用合成資料，無外部模型呼叫。

## 三角色任務協調器（離線原型）

以 #352 的研究稽核程式為基礎。可在 repo 根目錄用下列命令選擇任務。

```sh
python3 -m aos.orchestrator nav
python3 -m aos.orchestrator risk --case zero_risk
python3 -m aos.orchestrator joint
python3 -m aos.orchestrator screen --min-nav-twd 110 --max-tracking-error-pct 4
python3 -m aos.orchestrator screen --min-nav-twd 110 --max-tracking-error-pct 3
```

- `nav` 由 CIO 取淨值（TWD），`risk` 由 CRO 取核准追蹤誤差（%）。稽核角色依同一時間點的快照重播指定查詢，合計最多 2 次工具執行。
- `joint` 分派兩項查詢，兩份計畫預檢後才開放執行。稽核再逐項重播並比對證據與回執，合計最多 4 次。先檢查工具範圍、呼叫數、列數、工作時間和快照位元組總預算。`reserved_limits` 為預留上限。
- `screen` 加入呼叫者明定的兩項研究門檻。CIO 判斷淨值是否達下限，CRO 判斷追蹤誤差是否在上限內，等於門檻算符合。4 代表 4%。範例合成淨值為 110 TWD、追蹤誤差為 4%，最後一例會因風險超標而轉人工判讀。例子只示範條件分歧，門檻由呼叫者提供。

符合全部條件才輸出 `COMPLETE` 和查驗過的數值。判斷相反時，`NEEDS_REVIEW` 保留各角色的條件與判斷供人工查閱。兩項均未達標為 `CRITERIA_UNMET`。原研究未完成為 `ABSTAIN`，稽核或證據衝突為 `BLOCKED`。以上四種未完成情形均扣留數值並回傳結束碼 1；參數錯誤為 2。人工判讀只是一個報告狀態。

Validation Gate 執行全部六個合成案例及分派、預算、衝突、回執測試。這個原型的角色意見由固定規則產生，稽核沿用相同計算工具。研究效果和正式多 Agent 准入仍待評估。回退時可 revert 協調器提交，保留 #352 稽核入口。

## 單、雙、三 Agent 配對實驗

執行器 `82f23bcd167cc791fce48032a044cbc76d0dee3d`，從 repo 根目錄以獨立程序執行 `python3 -m aos.multi_benchmark`。實驗在程序內暫時替換初次證據輸出並記錄實際 worker 呼叫，避免與其他任務共用 Python 程序。[逐題觀測](../../examples/aos_multi_benchmark/results.json) 保留各組的順序、來源、工具、原因與耗時。時間屬單次本機觀測，重跑時含時間的結果摘要會改變。

三組都回答同一個淨值（TWD）與追蹤誤差（%）問題，逐題共用合成快照、決策時間、工具範圍與 4 次呼叫上限。單 Agent 取兩項證據，雙 Agent 分工查詢，三 Agent 由協調器在雙 Agent 完成後增加稽核重播。每題輪替起始組。正常題須同時符合數值、單位、來源摘要、基準日及可用時間。負向題須停止出報並符合預期原因。無效計畫還須實際呼叫 0 次。

| 結果 | 單 | 雙 | 三 |
|---|---:|---:|---:|
| 正常及零值題證據正確 | 2/2 | 2/2 | 2/2 |
| 缺值、晚到、單位錯誤、無效計畫攔截 | 4/4 | 4/4 | 4/4 |
| 首次報告的數值、單位、來源被改動後攔截 | 0/3 | 0/3 | 3/3 |
| 共用快照錯誤攔截 | 0/1 | 0/1 | 0/1 |
| 實際工具呼叫總數 | 18 | 18 | 30 |
| 十題總耗時（秒） | 2.616 | 2.905 | 3.849 |

首次報告錯誤在工具驗證後、報告取摘要前注入一次。原始回應仍正確，稽核重播可發現差異。共用錯誤題將來源提供的追蹤誤差設為 9%，獨立參考答案為 4%，三組均照錄 9%。本次資料只涵蓋固定合成流程，計畫與工具皆固定，外部模型呼叫與支出皆為零。此結果只量到加做重播的攔截效益，無法分離角色數與額外查詢的效果，亦無法判定真實投資研究品質。

## 稽核 Agent 的追蹤誤差獨立重算

從 #357 的基底 `65534820f17dbe3f1e17ad84f4dfeea201894118` 增加選用的第二份合成證據。重跑舊基線與新實驗時分別執行以下兩行。

```sh
python3 -m aos.multi_benchmark
python3 -m aos.multi_benchmark --independent-te
```

稽核 Agent 與協調器也接受 `--independent-te`。例如 `python3 -m aos.orchestrator joint --independent-te`。Python 呼叫端以 `panel=WeeklyPanel(raw, expected_sha256)` 傳入週報酬原文及可信端另存的摘要。省略 panel 時沿用原本的同源重播。提供 panel 時，如遇摘要錯誤、未齊週次、日期或單位不合、晚於決策時間等問題，會停止出具數值。

[固定週資料](../../fixtures/aos_independent_te) 使用獨立列出的合成投資組合與基準報酬。正常與共用錯誤題都讀 standard.json，零值題讀 flat.json。兩份資料各有 26 個連續週六結束的週期，最後一週截至 2026-12-05。對應 [v4.3 完整樣本](../../scripts/performance_active_risk.py) 的計算，逐週以投資組合報酬百分比減基準報酬百分比，取樣本標準差（分母 n−1）乘 √52，結果單位為 %。逐週輸入與報告均使用未四捨五入的資料，允許 10⁻⁹ 個百分點的浮點差。衝突時回報 INDEPENDENT_TE_CONFLICT，扣留數值與篩選結論。

[本機逐題結果](../../examples/aos_multi_benchmark/independent-te.json) 中，三 Agent 組符合 10/10 題預期。共用來源錯把 4% 記為 9% 時，單、雙 Agent 仍照錄，新增重算的三 Agent 組攔截 1/1。三組執行工具分別為 18、18、30 次。週報酬資料只提供給三 Agent 組，另有本機讀檔與重算成本。此實驗只衡量固定樣本上額外證據的效用，無法證明真實資料供應者的獨立性。若兩份輸入同時出錯且相互吻合，仍可能漏判。原有基線可獨立重跑，回退可 revert 本次提交。

## 52 週財務稽核

基底為 #359 合併提交 `4323977fa8f80e02397f1eb4cd4889afb78421a5`。執行 `python3 -m aos.research_auditor --financial` 會從既有工具讀取四項合成主張，並以另存摘要的[持倉、週淨值和現金流](../../fixtures/aos_financial/weekly.json)重算。Python 入口為 `audit_financial(context, panel)`，使用可信執行端提供的 ReplayContext 和 FinancialPanel。四項都通過才發布 verified 與工具回執。衝突、缺項、未定義或來源未通過檢查時回傳 BLOCKED 並扣留整組數值。

| 指標 | 查核口徑 | 合成樣本 |
|---|---|---:|
| PORT_NAV | 期末持倉數量乘台幣單價加現金，另與最後一筆週淨值對帳，容差 0.01 TWD | 110 TWD |
| RET_DIETZ | 每週 Modified Dietz 連乘，年化指數 365.25 / 364，依 CRO 的百分比精度取兩位小數 | 10.04% |
| EFF_VOL | 52 筆週報酬的樣本標準差乘 √52，轉為百分比 | 10% |
| EFF_SHARPE | 此樣本年無風險利率固定 0%，週平均超額報酬除以週樣本標準差再乘 √52。零波動時未定義 | 1 |

樣本涵蓋 2025-12-06 至 2026-12-05 共 53 個週六。外部現金流歸入左開右閉的週期，依剩餘日數加權。首週第 3 天存入 7，報酬為 (113 − 96 − 7) / (96 + 7 × 4/7) = 10%。次週末提領 3，該週及其後各週報酬為零。百分比與比率比較容差為 10⁻⁹，僅吸收浮點誤差。定義依據為 [CRO 計算核心](../../scripts/cro_shared_core_v183.mjs)及[伺服器轉接器](../../scripts/cro_server_adapter_v183.mjs)。

此入口獨立於先前 26 週追蹤誤差案例。兩套資料都是離線合成樣本。Validation Gate 執行全部日期、金額、現金流、虧損、零波動、來源及各指標的負向案例。可 revert 本次提交回退，無資料遷移。

### 協調器自動稽核四項財務指標

從 repo 根目錄執行 `python3 -m aos.orchestrator financial`。Python 入口使用
`context = financial_context()` 和 `coordinate("financial", context=context, budget=task_budget("financial", context))`。
此任務保留原有工具權限。CIO 以快照與績效工具提交 PORT_NAV、RET_DIETZ、EFF_SHARPE，CRO 以風險工具提交 EFF_VOL。
兩份計畫都通過預檢才執行。預留 4 次查詢和 4 次稽核回放，任一計畫遭拒即 ABSTAIN，工具執行 0 次。

稽核 Agent 依固定分工重建計畫，逐份核對包含工具回執的完整聯合報告，再用上述 52 週資料重算。
預設讀取固定樣本，可信呼叫端可傳入另行固定摘要的 FinancialPanel。
成功時 `audit.target_sha256` 必須等於 `research_sha256`，`audit.status` 為 MATCHED，
`findings` 依指標 ID 列出四筆含單位及來源的結果。提交被替換、資料不合或任一指標衝突時，
回傳 BLOCKED 並扣留整組數值。資料仍為合成樣本，無外部模型或交易權限。
既有 joint、screen 與 26 週追蹤誤差案例維持原口徑。Validation Gate 全量執行
`test_aos_financial_audit.py` 和 `test_aos_orchestrated_financial.py`。回退可 revert 本次提交，無需資料遷移。

### 四項財務指標的三組對照評測

執行 `python3 -m aos.multi_financial_benchmark` 可重跑[逐題結果](../../examples/aos_multi_benchmark/financial.json)。每題輪替執行順序，三組共用主資料與 8 次工具上限。正常題要求四個數值、單位、來源摘要及資料日期全部符合。另對每個指標分別改錯主資料、提交數值、單位或來源摘要。提交錯誤僅注入首次輸出。攔截須符合預期原因且扣留全部數值。

| 離線組別 | 正常題 | 主資料錯誤攔截 | 提交錯誤攔截 | 工具次數 |
|---|---:|---:|---:|---:|
| 單 Agent | 1/1 | 0/4 | 0/12 | 68 |
| CIO、CRO | 1/1 | 0/4 | 0/12 | 68 |
| CIO、CRO、稽核 | 1/1 | 4/4 | 12/12 | 136 |

只有第三組回放提交並取得獨立 52 週資料，結果衡量整套稽核流程。這 17 題是固定故障案例，無法估計實際錯誤發生率。耗時隨執行環境變動，重播時比較逐題判定、報告摘要與工具次數。Validation Gate 全量執行 test_aos_multi_financial_benchmark.py。可 revert 本次提交回退，無資料遷移。

### 三組使用相同獨立財務資料

執行 `python3 -m aos.multi_financial_benchmark --matched` 可重跑[逐題結果](../../examples/aos_multi_benchmark/matched-financial.json)。省略旗標保留 #365 基線。三組使用同一主資料、工具上限及 52 週樣本。單、雙 Agent 在評測中加入相同的數值重算與樣本核對。三 Agent 組先回放提交，12 題在回放時即攔截，剩餘 5 題進入重算。每題以 recomputed 記錄是否重算，upstream_report_sha256 保留上游報告摘要。

| 組別 | 主資料錯值 | 提交錯值 | 單位錯誤 | 來源摘要錯誤 | 工具呼叫 |
|---|---:|---:|---:|---:|---:|
| 單 Agent 加重算 | 4/4 | 4/4 | 0/4 | 0/4 | 68 |
| 雙 Agent 加重算 | 4/4 | 4/4 | 0/4 | 0/4 | 68 |
| 三 Agent 含回放 | 4/4 | 4/4 | 4/4 | 4/4 | 136 |

三組均通過正常題。與 #365 比較，獨立重算讓前兩組各多攔截 8 題。完整提交回放還能識別數值正確但單位或來源摘要遭替換的 8 題。此差異來自受測流程，無法單獨歸因於 Agent 人數。本機重算不計入工具呼叫。Validation Gate 透過 test_aos_multi_financial_benchmark.py 執行兩組完整矩陣。可 revert 本次提交回退，無資料遷移。
