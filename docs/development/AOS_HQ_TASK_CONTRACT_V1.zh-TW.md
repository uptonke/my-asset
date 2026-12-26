# H　AOS × HQ 任務、成果與審閱契約

提供 HQ 0.3.1 的離線串接依據。所有範例固定為 `SYNTHETIC`，畫面一律標示「模擬」。讀取器不連網、不寫入、不觸發工作，也不產生持有人授權。請保留 [HQ 0.3.0](HQ_V030.md) 的公開監控與私人持倉入口。

## 給 HQ 開發者

1. 在 repo 根目錄執行 `python3 -m aos.hq_task_contract > /tmp/hq-samples.json`。檔案包含十個可重現的獨立案例。開發時以測試或使用者選取的檔案傳入，不要在 HQ 新增網路請求。
2. 在 assets/hq 同層模組匯入下列 API。顯示 `view.completed / view.total` 步、任務編號、執行編號、最後事件時間及狀態。即使完成三步，也要等到成果查驗成功才可顯示待審。
3. 審閱卡列出結論、證據來源與資料日、未查證事項、成本及範圍。「核准」和「退回」只建立請求。保留原請求，直到 AOS 回覆並通過比對，才顯示對應的模擬結果。網路或通道未接入時保持草稿，不要將請求丟進私人授權目錄。

```js
import { assignTask, readTask, readTaskHistory, requestReview } from './aos-task-contract.mjs';

const samples = JSON.parse(await file.text());
const history = await readTaskHistory(Object.values(samples));
const view = await readTask(samples.pending);
const draft = assignTask('PORTFOLIO_REPORT');
const review = await requestReview(samples.pending, 'RETURN', 'CHECK_SOURCE');
```

上例中 `draft` 是新任務，`review` 針對既有的 pending 範例。每個範例的任務 ID 都不同，不能把 samples.returned 當成這次送件的回執。完整雙向測試見 [Node 往返測試](../../tests/test_hq_task_contract.mjs)。真實服務未啟用。禁止從模擬時間、畫面點擊、報告存在、別筆回執或驗證失敗推定成功。

## 命令與範例執行端

[Python 參考實作](../../aos/hq_task_contract.py) 的 `SyntheticRun` 只在記憶體內推進單一任務。建立實例代表受理，`advance()` 每次完成一步，三步後 `publish()`，再由 `review(command)` 核對請求與目前狀態。未發布前可用 `stop(status)` 結束。每次呼叫 `bundle()` 取得完整快照。時間固定從 2026-01-02 10:00:00 UTC 開始，每筆增加一秒，供回放使用。

| task_kind | HQ 既有草稿 | actor | conclusion 與顯示文字 |
| --- | --- | --- | --- |
| PORTFOLIO_REPORT | 投資組合研究報告 | CIO | HOLDINGS_ONLY　只涵蓋持倉，未包含現金 |
| CONCENTRATION_REVIEW | 集中度風險檢視 | CRO | NO_LIMIT_CONFIGURED　未設定集中度上限 |
| EVIDENCE_REVIEW | 研究證據複核 | AUDITOR | SECOND_SOURCE_MISSING　缺少第二個獨立來源 |

兩種命令均為封閉物件，共同欄位為 `schema_version=AOS_HQ_TASK_COMMAND_V1`、`mode=SYNTHETIC`、`action`、`request_id`（小寫 UUIDv4，重送同一請求沿用原 ID）。不接受任意提示詞、持倉、路徑、模型或權限欄位。

- `ASSIGN` 另帶 `task_kind`。合成器以 request_id 為 UUIDv5 命名空間，分別以 task_kind 和字串 run 產生 task_id 與 run_id。新執行必須用新的 request_id。
- `REVIEW` 另帶 `task_id, run_id, expected_seq, log_sha256, result_sha256, scope, decision, reason`。使用新的 request_id。僅接受 seq 5 的待審成果，scope 固定 RESEARCH_ONLY。APPROVE 的 reason 為 null，RETURN 必須選 CHECK_SOURCE 或 CHECK_METHOD。回執前的日誌與成果 SHA-256 都須符合。核准只表示已審閱這一份研究。退回不會重跑或原地改寫。終態不再接受任何操作。

## 快照、進度與終態

快照包含 `assignment, task_id, run_id, events, pin, result, evidence` 七欄。events 是 UTF-8 JSONL 字串，每行含結尾 LF。pin 是整串原始位元組的小寫 SHA-256。result 與 evidence 在成果發布前均為 null，發布後為兩段獨立 UTF-8 JSON 字串。三種內容均採平面物件、ASCII 鍵排序、無額外空白，附件沒有結尾 LF。請保留字串原貌。日誌最多六筆，最多 8192 個字元。

每筆事件具有 `schema_version=AOS_HQ_TASK_EVENT_V1, mode=SYNTHETIC, task_id, run_id, seq, occurred_at, event_type`。seq 自 1 開始連續遞增，UTC 秒精度 YYYY-MM-DDTHH:mm:ssZ 不可倒退。下表列出各事件的其餘必要欄位。

| 事件 | 必要欄位 | 畫面狀態 |
| --- | --- | --- |
| TASK_ACCEPTED | request_id, task_kind | ACCEPTED，0/3 |
| STEP_COMPLETED | actor, step | RUNNING，依序為 CHECK_EVIDENCE、REVIEW_FINDINGS、PREPARE_SUMMARY |
| RESULT_READY | result_sha256 | AWAITING_REVIEW，3/3 |
| REVIEW_RECORDED | actor 固定 SIMULATED_OWNER，另帶 REVIEW 的 request_id、expected_seq、log_sha256、result_sha256、scope、decision、reason | APPROVED 或 RETURNED，3/3 |
| TASK_STOPPED | status, reason_code | 保留已完成步數，無成果與核准入口 |

停止狀態與原因固定配對。FAILED 對應 PROCESSING_ERROR，UNAVAILABLE 對應 SOURCE_UNAVAILABLE，PARTIAL 對應 INCOMPLETE_COVERAGE 且至少完成一步，CANCELLED 對應 REQUEST_CANCELLED，INTERRUPTED 對應 WORKER_STOPPED。截斷或缺少結尾 LF 屬資料不可驗證。合法前綴僅能顯示最後已確認階段，不表示連線存活。

## 成果、回執與歷史

- `AOS_HQ_RESULT_V1` 綁定 mode、task_id、run_id、conclusion、evidence_sha256、unverified=LIVE_PRICES、cost_usd_micros=0、scope=RESEARCH_ONLY、execution_permission=false、ledger_write_permission=false。零成本只適用於此合成器。
- `AOS_HQ_EVIDENCE_V1` 綁定相同 mode 與 ID。固定合成來源 SYNTHETIC_HOLDINGS，market_date 為 2026-01-02，includes_cash=false、limit_configured=false、independent_sources=0。兩份附件均以 schema_version 表示版本。
- [讀取器](../../assets/hq/aos-task-contract.mjs) 的 `readTask(bundle, review)` 驗證整份回覆、前五行摘要、成果與證據，以及發出的原始審閱命令。歷史回放省略第二參數。新派工用 `readTask(bundle, draft)` 比對保留的原始 ASSIGN 命令。出錯時移除先前成果和決定，顯示「資料不可驗證」。不要顯示未驗證的原文。
- `readTaskHistory(bundles)` 在同批快照內按 run_id 合併相同前綴，保留最長版本並按最後事件時間倒序排列。互斥回執、同 ID 不同內容、跨 run 重用請求或任務 ID 都會拒絕整批。它不保存歷史。pin 與內容一同交付只證明內部一致，無法證明持有人身分、原始來源或全域最新狀態。

## 驗收

Validation Gate 執行 `python3 -m unittest discover -s tests -p test_aos_hq_task_contract.py`、`node --test tests/test_hq_task_contract.mjs`。案例包括三類任務、雙向命令、兩種決定、五種停止、錯序、重複鍵、跨任務拼接、篡改附件、過期決定和歷史分歧。正式接入仍需受信任身分、持久防重送、獨立摘要與授權驗收。決策見 [ADR 0023](../adr/0023-aos-hq-task-contract.md)。
