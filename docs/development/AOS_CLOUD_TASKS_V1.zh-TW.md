# 雲端手動研究｜佇列、執行器與私人結果保存

[佇列](../../sql/aos_cloud_tasks_v1.sql) 與 [執行器](../../sql/aos_cloud_task_worker_v1.sql) 分開安裝。合併不會建表、建立授權、登記排程或啟用工作流。正式安裝、私人資料讀取範圍、憑證、報告保存期限及啟用均另行核准。

## 身分與受理

沿用 price_reader_owner_v105 的單一持有人映射。aos_tasks.policy 預設空白，每個任務種類獨立開通。現有本機及雲端定期監控授權不會自動轉用。移除政策或更新授權世代，舊票立即失去後續提交資格。已完成的報告仍由原持有人且符合目前映射者讀取。

Portfolio Terminal 在持有人確認後，以登入身分呼叫 aos_task_submit_v1(request_id, kind, expires_at)。request_id 為新 UUID v4，expires_at 必須在伺服器現在時間後 60 秒內。僅接受 HOLDINGS、TW_CLOSE、DAILY。只送任務代碼，禁止自由文字、帳密、明細或額外參數。

相同 ID 與種類在有效請求下回傳原狀態。相同 ID 不可改派，同種任務同時最多一筆待執行或執行中。逾時先查原 ID，不自動產生新 ID。不同種類可獨立進行。

## 進度與讀回

- QUEUED 表示資料庫受理。GitHub 接受派送後仍屬排隊，直到成功領取。
- 私有 claim(request_id) 僅能成功一次，取得當次票據、種類與臺北執行日。狀態為 RUNNING。
- 私有 finish(request_id, ticket, outcome, body) 需相同有效票據。成功交付 DELIVERED 或日報部分交付 PARTIAL 需提供 1 至 262144 bytes 的非空報告。BLOCKED、UNAVAILABLE 不可附報告。完成後不可覆寫。
- 排隊或執行各逾 15 分鐘（含）、跨臺北日、授權失效均顯示 INTERRUPTED。不得用前一份報告補上。私有 claim 和 finish 不授權給 anon、authenticated 或 service_role。
- aos_task_read_v1() 依受理時間回傳最近 20 筆，不含內部權限、票據與正文。aos_task_read_v1(request_id) 查單筆並附 report，查無回傳 null。資料可跨連線與日期保存。HQ 仍維持 connect-src 'none'，未接雲端讀取。由終端機篩出必要狀態，報告正文留在私人終端機。

## 第二段執行器

獨立於每日定時研究，不消耗每日補試名額。持有人送出後即可關閉電腦。啟用後由 Supabase Cron 每分鐘呼叫一次私有 dispatch_next()，每次最多送出一筆有效任務。沿用 Vault 的 AOS_GITHUB_DISPATCH_TOKEN，固定呼叫 main 的 [工作流](../../.github/workflows/aos-cloud-task.yml)，唯一輸入是任務 UUID。HTTP 200 或 204 後標記已派送。傳輸失敗記入 Cron 失敗紀錄，未過期者下次仍可派送。回應遺失可能重送，資料庫只允許領取一次。已派送卻沒領取的任務到期即中斷。

[Python 執行器](../../aos/cloud_task_worker.py) 使用 publishable key 走 anon 角色，另以 x-aos-task-key 驗證獨立密鑰。每次 RPC 重查密鑰、持有人、授權世代及任務狀態，領取後須附當次票據。每個任務最多讀取一次 portfolio_db 第 1 列的投影，包含歷史日期與資產值、最新 valuation，以及交易的 date、type、ticker、shares、category、totalCashFlow、subscription。持倉分析也需要交易及 NAV 以查核快照。逐種類授權前須確認此完整範圍。研究結果只存入私人佇列，資料庫管理員可讀明文，無自動清除。工作流不保存報告附件或輸出私人正文。

| 種類 | 來源與檢查 |
| --- | --- |
| HOLDINGS | 使用 48 小時內通過核對的持倉快照，可套用 policy.rules。 |
| TW_CLOSE | 先驗證當日及前一交易日的盤後封存與摘要雜湊，再讀取私人資料。資料庫限定先當日再前 14 天內一日，執行器按 XTAI 選定日期。 |
| DAILY | 沿用相同盤後驗證，再取得晨報，與定時日報共用研究及規則處理。晨報缺件或過期只交付 PARTIAL。 |

休市或缺盤後資料回報 UNAVAILABLE，核對失敗回報 BLOCKED。無法確認回寫時由終端機依原 ID 查詢。執行超過工作流 12 分鐘上限遭取消時，依資料庫 15 分鐘期限判定中斷。

## 另行核准後的安裝與停用

1. 先確認持有人映射、晨報、盤後、portfolio_db、Vault 與既有 HTTP 擴充，再依序安裝佇列及執行器 SQL。
2. 限制 GitHub Environment `aos-cloud-tasks` 僅 main 可用。設定 SUPABASE_PUBLISHABLE_KEY 變數及獨立 AOS_TASK_KEY secret（32 隨機位元組轉 64 位小寫十六進位）。由安全通道只將該字串 UTF-8 的 SHA-256 位元組寫入 aos_tasks.worker_key.key_hash。
3. 分別建立核准的 policy，設定 repo 變數 AOS_TASK_ENABLED=true，最後由受信任管理角色執行 `select cron.schedule('aos-task-dispatch-v1','* * * * *','select aos_tasks.dispatch_next()')`。此操作未包含在安裝檔。
4. 停用時移除對應 policy。全面停用另清空 worker_key、關閉 AOS_TASK_ENABLED、撤銷專用 secret 並以 cron.unschedule 移除上述工作。密鑰異動會使未完成任務失效，不能收回已傳出的資料。保留既有報告與共用派送憑證。未啟用時可直接回退 PR。

## 驗收與下一段

Validation Gate 的 aos-postgres 16 / 17 於 close_disposable 執行 [合成測試](../../tests/aos_cloud_tasks.sql)。涵蓋預設禁止、持有人隔離、過期、去重、錯誤票據、禁止改寫、摘要與正文隔離、撤銷及重授。禁止對正式專案執行測試檔。

同一拋棄式資料庫在 Cron fixture 後執行 [執行器權限測試](../../tests/aos_cloud_task_worker.sql)。財務 CI 執行 `python -m unittest discover -s tests -p test_aos_cloud_task_worker.py`，含同來源定時與手動日報全文對照。

## 第三段終端機與 HQ

登入 Portfolio Terminal，進入 AGENT 研究工作台的「雲端研究任務」。選擇持倉研究、台股盤後或個人日報，確認派送後只送 UUID、種類及 50 秒期限。收到排隊狀態後可關閉終端機。未確認時，以「核對原請求」查詢同一 UUID，禁止自動重送。關閉、切換區段或登出會清除本頁狀態，回來請先查詢最近 20 筆。

「查詢最近 20 筆」依受理時間列出跨日摘要。更新單筆或閱讀後聚焦該筆，重新查詢可回清單。單筆 RPC 可能包含私人正文，只有按下閱讀才以純文字呈現。帳號變更與頁面離開取消在途讀取。

「分享狀態快照至 HQ」開啟同源分頁的任務中心。AOS_CLOUD_TASKS_V1 只含版本、核對時間 sent（Unix 毫秒）及 tasks，每筆僅臺北日期 day、種類 kind 與狀態 status。無 ID、授權、金額、持倉、規則或報告。自核對起最多 60 秒有效，重新查詢、關閉或登出停止分享。HQ 不連 Supabase、不自動更新、不改本機任務或動畫。資料庫撤銷不會主動通知已開啟的快照。

UI Acceptance 執行 `node --test tests/test_hq_v0525.mjs` 與合成瀏覽器抽樣。正式關機執行、跨連線查回及漏跑告警仍待驗收。此段無資料庫變更，可回退前端 PR 並重新載入兩個頁面。已受理任務仍依原政策執行。見 [ADR 0038](../adr/0038-aos-cloud-tasks.md)。
