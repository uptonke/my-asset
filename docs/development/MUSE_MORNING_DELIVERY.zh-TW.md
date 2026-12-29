# Muse 晨報交付與撤銷

基準為 main `e62c8576b030677b6e2f47b8cea9433c5fd83b07`。此版本取代 #465 的全文寫入提案。合併只交付程式碼，建表、部署、發證與排程均未授權。

## 每日流程（Asia/Taipei）

- 08:30 由 Muse 製作國際硬新聞晨報，完成後保留當日摘要，隨即送交。全文留在 Muse。AOS 不編稿，不呼叫 Gemini。
- 09:15 補寫工作只查今天是否有資料。收到 PRESENT 即結束，收到 MISSING 才讀取 Muse 已保存的當日摘要。沒有摘要就告警，不能重新產製。連線失敗或結果不明也須告警，不可當成缺件。
- 使用 [Muse 的呼叫端](../../aos/morning_delivery.mjs)。正常交付用 `await museSender(publishToken, audit)('publish', summary)`。補寫工作用 `await checkWindow(museSender(repairToken, audit), loadSaved)`。兩個工作分別由自己的祕密庫注入憑證。`loadSaved(date)` 只查 Muse 有效成品，缺件回傳 null。`audit` 須寫入持久的私有任務紀錄。工作若拋錯，由 Muse 的告警管道通知持有人。
- 若 Muse 執行環境無法安全保管憑證、發送受限 HTTPS 或保存成品，維持停用。禁止將憑證放入提示詞、對話、GitHub、Pages、HQ、瀏覽器儲存或工作輸出。

## 合約

固定專案的 HTTPS POST 路徑為 `/functions/v1/muse-brief/{publish,check,repair}`。使用 `Content-Type: application/json` 和 `x-muse-token`，禁止重新導向。check 的 JSON 為 null。publish 和 repair 只收下例六欄。範例時間僅供合成測試，實際交付須用當日真實完成時間。

```json
{"version":"AOS_MACRO_BRIEF_V1","date":"2026-12-27","at":1798334100000,"count":1,"headline":"合成事件","limited":true}
```

`at` 為 Unix 毫秒，`date` 為臺北當日，`count` 是非負整數，零則的 `headline` 必須為 null。`limited` 表示查核受限。沒有全文、網址、指令或金融欄位。資料庫時鐘拒絕未來或跨日時間。每天一列，正常送交僅允許相同或較新的完成時間覆蓋。補寫即使遇到競爭也無法更新已存在的列。

回覆只有請求 ID 及固定結果碼。成功寫入為 STORED。資料庫會在 morning_private.attempts 記錄請求 ID、時間、操作和結果。輸入遭拒或資料寫入失敗時，以 INVALID、STALE 或 FAILED 留下紀錄。若交易或資料庫連線不可用，Edge 紀錄 UNCONFIRMED。到不了 Edge 的請求由 Muse 留存。不得記錄請求內容、原始錯誤、連線字串或憑證。

## 持有人核准後才能開通

1. 核對專案與持有人綁定 `price_reader_owner_v105`。本版假設 #465 尚未建表。若表已存在，停止並另審遷移，禁止刪表或覆寫舊資料。
2. 核准後由管理員執行 [SQL](../../sql/aos_morning_brief_v1.sql)。muse_gateway 預設 NOLOGIN，只授予專用 schema 使用權和固定程序執行權。核對部署環境的 PUBLIC 繼承權、金融表及其他程序，若存在越權路徑不可開通。不要授予 authenticated、service_role 或其他角色給此帳號。
3. 另經核准後，只為 muse_gateway 設定隨機密碼和 LOGIN。將專用 TLS 連線字串保存為 Edge Secret `MUSE_GATEWAY_DSN`。不可使用 postgres、服務金鑰或使用者登入權杖。Muse 不取得資料庫連線。
4. 以祕密管理器分別生成兩份獨立的 32 隨機位元組小寫十六進位憑證。Edge Secrets 使用 `MUSE_PUBLISH_TOKEN` 與 `MUSE_REPAIR_TOKEN`。前者只分發給 Muse 生產端，後者只分發給補寫工作。缺少對應憑證或兩者相同時拒絕。
5. 核准部署後，僅對 muse-brief 函式使用 `supabase functions deploy muse-brief --no-verify-jwt`，由函式驗證專用憑證。不要改其他函式或全域 JWT 設定。先在隔離專案核對拒絕錯誤憑證、登入持有人讀取、跨日、競爭與稽核，再由持有人授權啟用 Muse 的 08:30 交付和 09:15 補缺。PR 不包含正式排程或啟用工作。

## 撤銷與回退

1. 停用相應的 Muse 交付或補寫工作。刪除對應的 Edge Secret 及 Muse 端憑證，驗證舊憑證被拒。輪替時兩條通道分別處理。無須停掉晨報本身。
2. 緊急停寫時由管理員立即執行以下操作，再停用函式並刪除專用 DSN。撤銷會阻止後續呼叫，須以請求 ID 核對在途交易。

```sql
revoke execute on function morning_private.deliver(text,jsonb,uuid) from muse_gateway;
alter role muse_gateway nologin password null;
```

3. 要停讀時另外撤銷 authenticated 對 public.morning_status_v1() 的 EXECUTE。回退前端時保留摘要和稽核紀錄。不可回復舊全文寫入端。

## 驗收

CI 使用 PostgreSQL 16、17 的隔離資料庫執行 tests/aos_morning_acl.sql，Node 執行 tests/test_hq_v057.mjs，UI Acceptance 以合成資料產生以下截圖。登入終端機後按「HQ 晨報」，保留原分頁，每分鐘讀取狀態。一般 HQ 仍支援本機檔案。

| 畫面 | 目視重點 |
| --- | --- |
| muse-delivered.png | 桌面顯示已交付、時間、1 則和來源限制 |
| muse-updated.png | 桌面顯示 2 則與新標題，舊內容消失 |
| muse-missing.png | 手機顯示「今日晨報未交付」 |
| muse-expired.png | 手機顯示未交付及過期日期，不顯示舊標題 |

只有綁定持有人能讀取當日摘要。過去資料僅回傳最近日期。查詢錯誤顯示無法核對，雲端批次不顯示 LIVE。合成驗收不代表 Muse 已交付或正式 Supabase 已啟用。

## HQ 晨報連線

- 投資終端機登入並完成載入後，按「HQ 研究總部」會開啟辦公室並自動連接晨報。按「HQ 晨報」可直接查看總體經濟研究部。每個終端機分頁同時連接一個 HQ。
- 直接開啟 HQ 時，到「總體經濟研究部」按「連接雲端晨報」。在新分頁登入，兩分鐘內完成後回到原 HQ。請保留終端機分頁。若瀏覽器阻擋開窗或配對逾時，改從終端機按「HQ 晨報」。
- 每分鐘查詢交付狀態，摘要預設收合。登出後應清除摘要，連線中斷時可重新連接。選擇本機檔案會切換來源。單檔回放不自動更新。
- 驗收桌面連接與手機入口各一例。核對登出、錯誤來源分頁、今日未交付及過期狀態。詳見 [ADR 0034](../adr/0034-hq-morning-connection.md)。
