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
| HOLDINGS | 使用最近一期經核對的 v2 週 NAV，列明估值日、行情截止與擷取時間，可套用 policy.rules。 |
| TW_CLOSE | 先驗證當日及前一交易日的盤後封存與摘要雜湊，再讀取私人資料。資料庫限定先當日再前 14 天內一日，執行器按 XTAI 選定日期。 |
| DAILY | 沿用相同盤後驗證，再取得晨報，與定時日報共用研究及規則處理。晨報缺件或過期只交付 PARTIAL。 |

HOLDINGS 以臺北最近已結束的週六為最早可接受估值日。週六擷取期間可沿用上期，新一期可立即使用。週日零時仍缺本期、擷取時間在未來或帳本在快照截止日後有異動，均停止交付。不得用舊價格推算異動後持倉。TW_CLOSE、DAILY 仍使用既有交易日行情與交易重建規則。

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

沿用 [HQ 0.5.25 操作與分享契約](HQ_V0525.md)。終端機確認後送出 45 秒有效的請求。未收到確認時保留原 UUID，暫停再次派送，請以原 ID 查詢。關閉後重新進入請先查詢最近 20 筆。

受理回覆須符合原 UUID 與種類。單筆讀回須符合查詢 UUID，臺北受理日期與任務狀態須符合時間欄位。私人報告依種類核對標題，盤後與日報另核對執行日期。報告保存在雲端私人佇列，HQ 僅取得狀態摘要。

本段無資料庫變更。回退前端 PR 並重新載入即可，既有任務仍依原政策執行。正式關機執行、跨連線查回與漏跑告警仍待驗收。

## 手機閱讀與手動研究風險提醒

在 AGENT 的「雲端手動研究任務」選擇持倉分析或個人研究日報，再點「風險提醒設定」。持倉分析依全部持倉市值計算，手動日報依台股持倉市值計算，兩者均不含現金。設定分開保存。單純台股盤後歸因不提供門檻。定時日報沿用原本獨立授權及設定。

可設定單檔占比、前三大合計占比（0 到 100）、HHI（0 到 1）及單檔下跌 1% 的市值減少額（0 到 9007199254740991 TWD）。空白表示移除該項，0 保留為有效上限。全部清空後確認儲存，即停用這四項。若另有個別標的配置區間，仍保留並執行。僅在後續報告內提示，不發送外部通知，不授予交易權限。

正式安裝須另行授權。由管理員在佇列和執行器安裝後套用 [aos_cloud_alerts_v1.sql](../../sql/aos_cloud_alerts_v1.sql)。未安裝時僅設定操作不可用。持有人透過登入身分呼叫 aos_task_alerts_v1(kind) 讀取目前版本與門檻，確認後帶入 revision 與 limits 整組取代四項上限。須已有該類任務的有效 policy，不能建立政策。版本過期或同類任務正在排隊或執行時拒寫。門檻不進 HQ、網址或瀏覽器儲存。

寬度 640px 以下逐檔分行。舊版未啟用提示僅在顯示時改用雲端說明。歷史報告保留產出時的判斷。驗收由 PostgreSQL 16、17 拋棄式測試及 UI Acceptance 桌機、手機合成案例執行。回退時還原前端，若已安裝則由管理員撤銷 authenticated 對 public.aos_task_alerts_v1(text,uuid,jsonb) 的執行權，已儲存規則仍有效。

## 手動研究風險提醒摘要

持有人呼叫 `aos_task_read_v1()` 時，每筆僅含 request_id、kind、day、queued_at、started_at、finished_at、status、risk_status。單筆正文 RPC、派送回執及定時日報維持原契約。風險狀態只對應該次任務，不能當成即時持倉或目前的授權狀態。

- HOLDINGS 交付或 DAILY 完整／部分交付時，沿用同次報告的風險判斷。ALERT 有提醒，NORMAL 已核對且無提醒，DISABLED 未啟用，UNVERIFIED 無法核對。晨報缺件不抹除已完成的持倉核對。
- TW_CLOSE、未交付、受阻、中斷及升級前紀錄均為 null。不得從正文補推，也不能當成 NORMAL。
- 新版 claim 回傳 risk_supported=true。執行器於 finish 同一交易寫入正文與狀態，狀態錯誤整筆回滾。舊版 claim 無此欄位，仍使用舊版 finish。終端機和 HQ 同時接受七欄舊摘要與八欄新摘要。門檻、標的、金額、觸發明細及正文不得進入摘要。

合併不安裝 SQL。另案核准後，先更新執行器及讀取端，暫停新派送並等在途任務結束，在已有佇列與執行器的資料庫單次套用[升級檔](../../sql/aos_cloud_task_risk_v1.sql)。原六參數 RPC 移至私有 schema 並撤銷直接執行權，公開入口只留七參數版本。驗收使用[拋棄式測試](../../tests/aos_cloud_task_risk.sql)，由執行器測試載入。

未安裝時可直接回退程式。已安裝時另案核准後暫停派送、排空任務，在同一交易移除公開七參數函式、將私有六參數函式移回 public 並僅授予 anon 執行權，以原佇列檔的函式定義還原讀取 RPC，保留歷史欄位，再回退程式。

跨週持倉比較的授權範圍與分解方式見 [Q-4](AOS_WEEKLY_COMPARE_V1.zh-TW.md)。未啟用時維持原投影。
