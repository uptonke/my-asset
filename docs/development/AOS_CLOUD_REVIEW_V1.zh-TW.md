# Q｜雲端手動研究核准與退回

[ADR 0039](../adr/0039-aos-cloud-review.md) · [資料庫](../../sql/aos_cloud_review_v1.sql) · [終端機模組](../../aos/cloud_review.mjs)

## 審閱範圍

持有人只對自己在雲端手動派送的 HOLDINGS、TW_CLOSE、DAILY 成果作決定。任務須為 DELIVERED 或 PARTIAL。部分交付必須保留缺件標示。核准僅表示已審閱該版本。退回只記錄原因，原報告、風險狀態與交付結果不變。兩者都不重跑、不下單、不發布、不授權讀取其他資料。定時日報、本機歷史及離線模擬不在此版範圍。

## 終端機與 HQ 分工

1. 已登入的私人終端機或雲端 HQ 私人審閱外頁以持有人身分 POST 至 Supabase RPC `aos_task_review_v1`，只傳 `{task_id}` 查一筆。task_id 即 [手動研究](AOS_CLOUD_TASKS_V1.zh-TW.md) 的 request_id。原摘要與單筆報告 RPC 不變。僅在 AWAITING_REVIEW 且持有人已打開同筆報告時提供審閱操作。
2. 顯示原報告、任務種類、臺北日期、交付狀態和缺件，再由持有人明確確認。核准選 APPROVE 且 reason 為 null。退回選 RETURN，原因限 CHECK_SOURCE（查來源）或 CHECK_METHOD（查方法）。不接受自由文字。
3. 確認後呼叫 `await prepareReview(taskId, body, pending, decision, reason)`。body 使用單筆 RPC 的原始 report，保留換行和空白。模組比對 UTF-8 SHA-256，產生新的 UUID v4 和 45 秒期限。回傳 null 就停止。再次確認登入者與選取任務未變，才將原物件 POST 至同一 RPC。伺服器限制最長 60 秒並在取得鎖後檢查到期時間。
4. 呼叫 `reviewProjection(taskId, response, request)` 核對送出回執。斷線或回覆不明時，保留原請求於當次登入記憶體，僅傳 task_id 查回後用原請求核對。禁止自動建立新決定。單純查看歷史則用 `reviewProjection(taskId, response)`。歷史表示當時的決定，期限只限制首次寫入。
5. HQ 辦公室內頁維持 `connect-src 'none'`。由終端機在既有已驗證的工作階段內傳遞獨立投影 `{task_id,state}`，僅連到目前列表同 ID 的已交付項目。不得修改既有嚴格七／八欄摘要。獨立登入時由[雲端 HQ 外頁](AOS_HQ_CLOUD.zh-TW.md)確認，終端機分享模式導回終端機確認，禁止用模擬按鈕送決定。不得向辦公室內頁傳送正文、指紋、原因、回執 ID、帳號、憑證。未連接、逾時、切換帳戶、撤銷、停止分享或模組回傳 null 時清空投影。通道與顯示規則見 [HQ 0.5.29](HQ_V0529.md)。

## 回執

所有回覆固定帶 schema_version=AOS_RESEARCH_REVIEW_V1、scope=RESEARCH_ONLY、task_id、state。僅下列前三種狀態可投影。

| state | 其他私人欄位及處理 |
| --- | --- |
| AWAITING_REVIEW | report_sha256。等待持有人操作 |
| APPROVED | report_sha256、review_id、reason、reviewed_at、expires_at。核准終態 |
| RETURNED | 同上。退回終態 |
| EXPIRED | review_id。未新增決定，重新讀取並確認 |
| STALE | 版本不符，停止使用舊報告 |
| CONFLICT | 已有其他決定或重用已提交的識別碼，查回原任務 |
| UNAVAILABLE | 找不到可審閱的任務、尚未交付或授權世代已變更 |

非持有人拒絕存取。格式不符、原因錯誤或效期過長直接拒絕。未安裝、RPC 失敗或回覆未核對時不顯示成功。每筆任務只允許一筆決定。同一已提交請求的全部欄位相同才可重取原回執。若政策異動，既有決定可供原持有人查閱，未審成果需在有效政策下另行派送。

## Q-2｜Portfolio Terminal 研究審閱

持有人在 AGENT 開啟已交付的雲端研究報告，終端機自動查詢審閱狀態，以排版前原始正文的 SHA-256 核對待審版本與歷史回執。版本不符時請重新開啟報告。部分交付仍保留缺件標示。

在報告下方核對任務短碼，選擇核准或選定「查來源」「查方法」後退回。取消確認或無法確認時不寫入。過期或衝突後須重新查詢。送出後若回覆遺失，在同一工作階段按「以原決定核對回執」，僅查詢原任務。原決定暫存在記憶體，重載後只能查詢伺服器現有紀錄。

CI 以合成資料抽驗桌機核准後回覆遺失、手機退回及取消零寫入。兩種操作都不會重跑、交易或發布。

## 驗證與回退

Validation Gate 執行 `node --test tests/test_aos_cloud_review.mjs`，並於 PostgreSQL 16、17 的 close_disposable 接續既有雲端任務測試執行 [SQL 案例](../../tests/aos_cloud_review.sql)。不在正式專案執行測試。

合併不安裝 SQL。須先具備雲端任務佇列，另案確認審閱範圍與保存期限後才單次套用升級檔。回執外鍵防止直接刪除所引用任務。未安裝可直接回退 PR。已安裝時另案撤銷 authenticated 對 public.aos_task_review_v1(uuid,uuid,text,text,text,timestamptz) 的 EXECUTE，停用入口並保留紀錄。
