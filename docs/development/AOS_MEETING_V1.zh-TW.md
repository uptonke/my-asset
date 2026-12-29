# Q-3｜研究協作回放

適用於雲端手動 HOLDINGS、TW_CLOSE、DAILY。每個 request_id 只領取一次，同次任務即一次協作。僅限研究，不授予核准、交易、發布、讀取正文或直接存取資料表的權限。

## AOS 寫入

[執行器](../../aos/cloud_task_worker.py) 收到 meeting_supported=true 才使用 [協調器](../../aos/orchestrator.py) 的四個進度回呼。依序為 CIO 開始、CIO 交付後 CRO 開始、兩份結果交給 AUDITOR、稽核重現通過後進入 REPORTING。缺序停止提交。交付成功時用原票據在 finish 一併保存四個相對微秒數。起點為第一次回呼，單調時鐘允許同值，總長小於任務的 15 分鐘上限。資料庫檢查形狀、次序和任務資格，時間由受信任執行器量測。

## 交給 HQ

Portfolio Terminal 在已驗證持有人工作階段，對選中的任務呼叫 public.aos_task_meeting_v1(task_id)。只接受目前政策世代、同一持有人及已交付任務。舊資料、未交付、撤銷或缺少證據回傳 null，不由報告文字、任務狀態或員工編制推測出席。

合成回應範例

```json
{"schema_version":"AOS_MEETING_V1","task_id":"11111111-1111-4111-8111-111111111111","kind":"DAILY","day":"2026-12-29","offsets_us":[0,3,3,9]}
```

沿用已驗證通道，獨立傳送 {version:"AOS_CLOUD_MEETINGS_V1",sent,meeting}，sent 為 Unix 毫秒，meeting 為上方五欄物件或 null。沿用雲端任務的來源、時效及防舊訊息檢查，不改 AOS_CLOUD_TASKS_V1，HQ 保持 connect-src 'none'。禁止附加名稱、正文、標的、金額、原因、憑證、帳號或其他欄位。

用 [meetingReplay(task, meeting)](../../aos/meeting.mjs) 綁定現行已驗證任務摘要的 request_id、kind、臺北 day 及 DELIVERED 或 DAILY PARTIAL。回傳 null 時立即清空。依 task_id、seq 去重及排序，不因輪詢而重播。斷線、停止分享、撤銷、切換帳戶或任務、逾時、讀取失敗一律清空，取消未播放動畫。

| seq | 事件 | 顯示含義 |
|---|---|---|
| 1–2 | START、JOIN | 協作開始、CIO 參與 |
| 3–4 | SUBMIT、JOIN | CIO 提交結果、CRO 參與 |
| 5–6 | SUBMIT、JOIN | CRO 提交結果、稽核參與 |
| 7–8 | HANDOFF | CIO、CRO 分別交給 AUDITOR |
| 9–10 | SUBMIT、END | 稽核提交重現結果、協作結束 |

以「研究協作回放」標示。發言動畫只代表提交結果，不生成對話。offset_us 為相對時間，無法推算絕對會議時刻。動畫可放慢，須與實際耗時分開。無法對應角色時只列事件。不可標示為即時會議。

## 驗收及回退

CI 以合成資料執行 test_aos_cloud_task_worker.py、test_aos_meeting.mjs 與 PostgreSQL 16／17 的 aos_cloud_task_worker.sql（含 aos_meeting.sql）。確認缺件、跨任務、私密欄位、權限、撤銷與錯序拒收。

合併後舊庫仍走原流程。待另行授權，確認新版執行器已上線、無進行中任務，於 risk v1 後單次套用 [升級檔](../../sql/aos_meeting_v1.sql)。不回填既有任務。HQ 通道及動畫另行接線。未安裝可直接回退 PR。安裝後先停用分享、撤銷讀取 RPC 執行權，另案還原七參數 worker 入口再回退程式，保留已記錄的證據。
