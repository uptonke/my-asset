# Q-6 私人投資研究週報

既有私人績效發布流程於週 NAV 更新後，在下一次成功產生報告時寫入
`performance_attribution.aos_weekly_brief`。沿用同一份輸入、原有發布與讀回核對。
重用基礎報告時也重建週報。沒有新排程、SQL、模型呼叫、交易或核准權限。
發布被跳過時不會另行寫入。週報隨父報告更新，不另存跨週檔案。

## 研究範圍

- 僅接受 portfolio_db/1 最新週六 v2 估值，臺北時間至下一個週六為止。核對帳本、行情日期、來源與估值指紋。
- CIO 依持倉市值呈現計價幣別和最大權重，不含現金。市場背景使用同日 ECON 全球股票基準台幣總報酬代理值。
- CRO 使用 HHI 與最大持倉單獨下跌 1% 的固定情境。僅引用同日、同來源面板的完整 Monte Carlo 研究，採 Student-t 收縮模型 13 週、20,000 次、95% VaR 與 ES。此處不重跑模擬，也不使用 Q-5 的滾動預測代替。
- 稽核重算持倉與情境，跨週沿用 Q-4 可比性規則。協調器比較最大權重與 HHI 的變動方向。指標分歧不代表投資建議或投票。

## 介面與驗收

`AOS_WEEKLY_BRIEF_V1` 綁定父報告 `nav_as_of`，固定 `research_only=true` 與
`execution_permission=false`。只有已登入的 Portfolio Terminal 顯示純文字正文。
完整為 DELIVERED，缺跨週比較、基準或尾部風險為 PARTIAL，本期估值或稽核失敗為 BLOCKED。

沿用使用者啟動的量化分享與既有時效、清除規則。HQ 的
`AOS_QUANT_STATUS_V1` 僅增加可選的 `weeklyBrief` 狀態，逾期顯示 STALE。
舊報告沒有欄位時不顯示入口。連結固定為 `./index.html#aos-weekly-brief`，
重新驗證後讀取當下可用的最新報告，請核對估值日。HQ 不接收正文、金額、標的或雜湊。

CI 使用合成週 NAV、來源替換、過期、缺件、錯誤參數及私密欄位拒收案例，
執行完整績效與 Monte Carlo 測試，桌機和手機各取一張週報樣本。
正式驗收需在下次發布後確認終端機的估值日期、交付狀態與 HQ 入口。
回退時還原本次提交並重建前端，原報告額外欄位可由舊版忽略。

## Q-7 週報提醒

每次組裝週報時在同一份私人報告附上 `alerts.status` 與 `alerts.evidence`。
終端機收合時顯示狀態，展開後依序列出稽核缺口、政策偏離、預測損失、
集中度及持倉漂移。每個類別只顯示一次。這是研究變化提示，沒有手機推播，
不影響既有個人風險門檻、排程、交易或授權。

- CIO 只採用 v4.4 在估值日生效、曝險已核對的核准政策。跨週逐檔比較不含現金的權重，
  新增及退出的一端為零。按絕對變化取最大一檔，同幅度依代號排序。
- CRO 沿用已重算的 HHI。檢查 Q-5 相鄰兩週的 52 週滾動預測，
  核對日期、模型版本、面板指紋、完整 18 組 VaR 與 ES 及其差額。
  合併 ES 上升項，列出組數與增幅最大的一組。與 Q-6 本期全歷史模擬分列。
- 變化採顯示精度，權重及 ES 取小數兩位百分點，HHI 取六位。
  顯示後非零的漂移、正向 HHI 或 ES 變化均列入，無額外重大性門檻。
- 正常為 NORMAL，有提醒為 ALERT。缺資料、無核准政策或核對失敗為 UNVERIFIED，
  另有可核對提醒時為 ALERT_UNVERIFIED。週報受阻由終端機直接標為未核對。
  HQ 僅接收可選的 weeklyAlert 列舉，沿用週報時效。舊版週報無提醒欄位時不推斷正常。

合成驗收包含各預測格、缺件與重複格、錯期、錯誤差額、權重同幅度、
無效授權與過期清除。沿用 Q-6 回退程序，無資料庫異動。

## Q-8 雲端週報狀態讀取契約

這一階段提供 AOS 讀取端，尚未安裝或啟用。HQ 0.5.34 的雲端優先模式仍靠 Terminal 分享。
保留既有量化連線與 HQ 的 `connect-src 'none'`。若要關閉 Terminal 後仍能查看，
由有登入狀態的獨立受信任頁面呼叫下列模組，另行接上 HQ 分享通道。
不得把 JWT、Supabase 用戶端或私人報告交給 HQ。

```js
import { readWeeklyStatus } from './assets/js/aos-weekly-status.mjs';
const status = await readWeeklyStatus(client);
```

`client` 為已驗證的持有人 Supabase 用戶端。無參數 RPC `public.aos_weekly_status_v1()`
只查 `portfolio_db/1`，以 `price_reader_owner_v105` 與 `auth.uid()` 驗證。
讀取時核對發布版本、父報告與明細識別碼、週六估值日、研究權限及發布時間。
只回傳下列三鍵，不回傳報告 ID、原文、日期、指紋、金額、持倉或提醒依據。

```json
{"version":"AOS_WEEKLY_STATUS_V1","weeklyBrief":"PARTIAL","weeklyAlert":"ALERT_UNVERIFIED"}
```

| weeklyBrief | weeklyAlert |
| --- | --- |
| DELIVERED | NORMAL、ALERT、UNVERIFIED、ALERT_UNVERIFIED 或 null |
| PARTIAL | UNVERIFIED、ALERT_UNVERIFIED 或 null |
| BLOCKED | UNVERIFIED |
| STALE | null |

基礎報告超過 168 小時或臺北估值日加八天起算過期。重新發布不延長基礎有效期。
舊版缺提醒為 null，不得顯示正常。整筆 null 表示無可驗證狀態，包含缺件、格式錯誤、
非持有人與離線。讀取器無快取。接收端沿用 15 秒有效期，逾時、登出、換帳號、
撤銷、斷線與讀取失敗立即清除，丟棄前次連線的延遲回應。不可推論個別 Agent 完成。
正文入口固定為 `./index.html#aos-weekly-brief`，以開啟後重新核對的最新私人週報為準。

另行授權後才可由資料庫管理者安裝 `sql/aos_weekly_status_v1.sql`，需要 PostgreSQL 16 以上。
不新增表或表級授權。撤銷時移除 RPC 的 authenticated 執行權，回退可直接刪除該無參數函式。
CI 由 Validation Gate 在既有拋棄式資料庫執行 `tests/aos_weekly_status.sql`，
另執行 `node --test tests/test_aos_weekly_status.mjs`。合併本身不會安裝 SQL。

## Q-9 獨立登入雲端週報

後續版本擴充為[Q-10 雲端 HQ](AOS_HQ_CLOUD.zh-TW.md)，以下記錄 Q-9 原始交付。

由 HQ 設定選「獨立登入雲端週報」或直接開啟 `weekly-hq.html`，使用既有電子郵件和密碼。
登入頁在同一分頁載入 HQ，無須開啟 Portfolio Terminal。量化研究部顯示週報狀態，
風險管理部顯示提醒，正文仍需另行在終端機登入。此入口只提供週報，沒有同步其他部門。

- 獨立頁使用固定版本且核對 SHA-384 的 Supabase SDK，連線限制在專案 Auth 和 Q-8 RPC。
  不從網址接受登入資料，不持久保存 session，不共用終端機的登入儲存。重新整理須再登入。
  「登出週報」只登出本次 session。離開頁面會移除顯示，正式登出請使用按鈕。
- HQ 沿用 #538 的 weekly 通道、八秒讀取及十五秒時效，維持 `connect-src 'none'`。
  每次重連建立新隨機通道，只傳時間及 Q-8 三鍵狀態。兩個頁面同源，需共同信任部署內容。
  沒有可核對週報、讀取失敗、離線或逾時會清除顯示，可重新連接。登出及身分變更會關閉通道。
- UI Acceptance 使用實際 SDK、合成登入與 RPC 回應，在桌機與手機各驗一次 HQ 設定入口、
  顯示與登出。桌機再送含私密欄位的錯誤回應驗證清除。禁止 CI 登入正式服務。
- 依賴 #536 的已安裝 RPC 及 #538 的接收器。正式驗收需持有人登入並有可核對週報。
  不更動正式 SQL、授權、排程或其他雲端通道。回退此提交即可恢復原有 Terminal 分享流程。
