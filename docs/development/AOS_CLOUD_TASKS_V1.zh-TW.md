# 雲端手動研究第一段｜佇列與私人結果保存

僅交付 [SQL 契約](../../sql/aos_cloud_tasks_v1.sql) 與拋棄式測試。合併不會建表或啟用。正式安裝、私人資料讀取範圍、工作流憑證、報告保存期限及啟用均另行核准。此版本沒有會讀取持倉的雲端手動執行器。

## 身分與受理

沿用 price_reader_owner_v105 的單一持有人映射。aos_tasks.policy 預設空白，每個任務種類獨立開通。現有本機及雲端定期監控授權不會自動轉用。移除政策或更新授權世代，舊票立即失去後續提交資格。已完成的報告仍由原持有人且符合目前映射者讀取。

Portfolio Terminal 在持有人確認後，以登入身分呼叫 aos_task_submit_v1(request_id, kind, expires_at)。request_id 為新 UUID v4，expires_at 必須在伺服器現在時間後 60 秒內。僅接受 HOLDINGS、TW_CLOSE、DAILY。只送任務代碼，禁止自由文字、帳密、明細或額外參數。

相同 ID 與種類在有效請求下回傳原狀態。相同 ID 不可改派，同種任務同時最多一筆待執行或執行中。逾時先查原 ID，不自動產生新 ID。不同種類可獨立進行。

## 進度與讀回

- QUEUED 表示資料庫受理。觸發工作流尚未接入。
- 私有 claim(request_id) 僅能成功一次，取得當次票據、種類與臺北執行日。狀態為 RUNNING。
- 私有 finish(request_id, ticket, outcome, body) 需相同有效票據。成功交付 DELIVERED 或日報部分交付 PARTIAL 需提供 1 至 262144 bytes 的非空報告。BLOCKED、UNAVAILABLE 不可附報告。完成後不可覆寫。
- 排隊或執行各逾 15 分鐘（含）、跨臺北日、授權失效均顯示 INTERRUPTED。不得用前一份報告補上。執行器介面不授權給 anon、authenticated 或 service_role。
- aos_task_read_v1() 依受理時間回傳最近 20 筆，不含內部權限、票據與正文。aos_task_read_v1(request_id) 查單筆並附 report，查無回傳 null。資料可跨連線與日期保存。HQ 仍維持 connect-src 'none'，未接雲端讀取。後續由終端機篩出必要狀態，報告正文留在私人終端機。

## 驗收與下一段

Validation Gate 的 aos-postgres 16 / 17 於 close_disposable 執行 [合成測試](../../tests/aos_cloud_tasks.sql)。涵蓋預設禁止、持有人隔離、過期、去重、錯誤票據、禁止改寫、摘要與正文隔離、撤銷及重授。禁止對正式專案執行測試檔。

下一段接入受限執行器、觸發和來源驗證。再驗收關閉 HQ 後執行、跨連線查回、同來源同口徑對照及漏跑告警。回退見 [ADR 0038](../adr/0038-aos-cloud-tasks.md)。
