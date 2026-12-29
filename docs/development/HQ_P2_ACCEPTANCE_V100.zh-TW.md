# HQ 1.0 P2 聯合驗收紀錄與剩餘邊界

- **基準 `main` SHA**：`ffa9635`（含 PR #496–#520）
- **對應 HQ 版本**：`v0.5.28`（詳見 [HQ_V0528.md](HQ_V0528.md)）
- **安全與隔離邊界（皆維持不變）**：`connect-src 'none'`、雙樓層（1F/2F）、16 位成員、`sim / live / stale / unknown` 嚴格區分、無私密資料或帳號進入 CI／紀錄。

---

## 1. P2 四項驗收對照表

### P2-1｜桌面全流程抽樣
> Terminal 進入 HQ、連接持有人服務、核對授權、研究階段交接、私人端閱讀、撤銷及斷線清除。（真實帳戶操作另需持有人授權，不把私人內容放進 CI。）

| 檢查項目 | 狀態 | 依據與範圍 |
| --- | --- | --- |
| Terminal 跨分頁進入 HQ（`#quant-`、`#morning-`、`#cloud-tasks-`）與 hash 清除 | 合成已驗 | `tests/ui/hq.mjs`（`quantProjection`、`cloudBrief`、`cloudTasksProjection`）、`tests/ui/acceptance.mjs` |
| 連接持有人服務、核對授權（持倉／盤後／日報）、CIO→CRO→AUDITOR→COMPLETE 階段交接 | 合成已驗 | `tests/ui/hq.mjs`（`grantProjection`、`closeProjection`）、`tests/test_hq_v0519.mjs`–`test_hq_v0527.mjs` |
| 私人端閱讀導覽與四態雲端風險摘要（純 `./index.html`、`noopener noreferrer`、不帶私人參數） | 合成已驗（含 PR #515、#517） | `tests/ui/hq.mjs`（`taskCenter`、`grantProjection`、`cloudTasksProjection`）、`tests/test_hq_v0521.mjs`、`test_hq_v0525.mjs`、`test_hq_v0527.mjs` |
| 逐項／全部撤銷與斷線清除（`inbox`、`risk`、`live-task-history`、`phase-history`、`handoff-peer`、`cloud-tasks` 歸零） | 合成已驗 | `tests/ui/hq.mjs`（`grantProjection`、`closeProjection`、`cloudTasksProjection`） |
| 持有人真實帳戶桌面端到端操作（含真實本機 `terminal_read` 目錄選取） | 待持有人實機確認 | 依安全規則禁止進入 CI，須由持有人於本機可信桌面瀏覽器完成 |

---

### P2-2｜手機抽樣與退化路徑
> 雙樓層切換、找人、收合與返回、2D 降級、未支援目錄選取提示。（模擬目錄測試不能證明實機支援。）

| 檢查項目 | 狀態 | 依據與範圍 |
| --- | --- | --- |
| 雙樓層切換、找人／搜尋／狀態篩選、收合與返回（`#foldPanel`、3D/2D 切換、320/375/390/430/540px 零溢位） | 合成已驗 | `tests/ui/hq.mjs`（`portraitControls`、`status`） |
| 手機 3D 展開面板避讓左上樓層鈕（`#floor`）與下方模擬列（`#simulation`） | 實機發現並修正（`v0.5.28`） | 持有人實機 iPhone Safari 3D 截圖發現展開 `#panel` 蓋住 `2F 研究與治理` 右緣；`v0.5.28` 以 `#office3d:not([hidden]) ~ #panel` 調整並由 `tests/ui/hq.mjs`（`portraitControls`）回歸鎖定 |
| 窄螢幕預設 2D 降級（不載入 Three.js / `view.mjs`）、WebGL 遺失恢復與 `sessionStorage` 停用退化 | 合成已驗 | `tests/ui/hq.mjs`（`status`、`storageFallback`、`unsupportedPickerMobile`） |
| 未支援 `showDirectoryPicker`／`showOpenFilePicker` 提示（`連接持有人服務` 停用＋顯示桌面瀏覽器指引；Sofia 隱藏即時連線保留回放；總經隱藏 `macro.json` 連線保留雲端晨報與回放） | 合成已驗（`v0.5.26` 新增） | `tests/ui/hq.mjs`（`unsupportedPickerMobile`，輸出 `mobile-unsupported-picker.png`） |
| 實機手機瀏覽器（iOS Safari / Android Chrome）完整回歸確認 | 部分已目視、完整待確認 | 已於實機 iPhone 確認 3D、台北即時時鐘與風險卡片並修正面板重疊；完整觸控與多機種體感仍待實機覆核 |

---

### P2-3｜動態、標籤遮擋、減少動態效果、背景暫停與效能基線
> 檢查多人移動、電梯排隊、鏡頭縮放、標籤遮擋、減少動態效果及頁面背景暫停。記錄裝置、瀏覽器與重現條件，未量測前不宣稱效能達標。

| 檢查項目 | 狀態 | 依據與範圍 |
| --- | --- | --- |
| 16 人跨樓層多人移動、電梯排隊（`候梯中 · 第 N 位`、`搭乘中`）、單趟上限 2 人、碰撞分離與無死鎖 | 單元已驗（`v0.5.26` 擴充） | `tests/test_hq_v025_traffic.mjs`、`tests/test_hq_v0526.mjs` |
| 鏡頭縮放（按鈕／滾輪／雙指捏合／`R` 重設）與 3D 標籤避讓（`.pin` 之間、`.signal` 之間、`.signal` 與 `.pin` 零重疊且不超界） | 單元＋瀏覽器已驗（`v0.5.26` 強化） | `tests/test_hq_v0515.mjs`、`tests/test_hq_v0526.mjs`、`tests/ui/hq.mjs`（`checkSignals`、`checkPins`） |
| 減少動態效果（初始 `prefers-reduced-motion: reduce` 與執行中動態切換皆自動暫停並停止幀迴圈） | 單元＋瀏覽器已驗（`v0.5.26` 強化） | `tests/test_hq_v0526.mjs`、`tests/ui/hq.mjs`（`walkThrough`、`status`） |
| 頁面背景暫停（`visibilitychange` 同時暫停 3D 繪製迴圈與 `#time` 台北時鐘計時器，恢復前景後繼續）＋`pagehide`/`pageshow` WebGL 資源釋放 | 瀏覽器已驗（`v0.5.26` 強化） | `tests/ui/hq.mjs`（`walkThrough`） |

#### 實測效能基線（軟體繪圖環境，僅作再現基準）
- **量測時間**：2026-12-29（UTC）
- **裝置與系統**：Linux x86_64 遠端開發機（無實體 GPU）
- **瀏覽器與繪圖器**：Google Chrome `158.0.8127.36` · `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)`
- **重現條件**：本機靜態伺服器開啟 `hq.html`，視窗 `1440 × 900`，預設 3D 天際線開啟、自動畫質（`Auto`）、模擬 1× 運行中，採樣連續 20 幀 `requestAnimationFrame` 與設定面板 `#stats`：
  - `繪圖模式`：`WebGL 2`
  - `繪圖緩衝區`：`1007 × 579`（`自動畫質比例` 自動降至 `70%`）
  - `繪圖呼叫次數`：`8`（預算上限 `< 100`）
  - `辦公室快取`：`51,920` 個三角形 / `22` 次繪製；動態 `三角形數量`：`27,752`（合計 `79,672`，預算上限 `< 300,000`）
  - `幾何體 / 紋理`：`12 / 17`
  - `本機資源`：`37` 檔 · `1,344 KiB`
  - `JS 記憶體估計用量`：`12 MiB`
  - `畫面間隔`：平均 `49.2 ms`（`p95: 150 ms`、`20.34 FPS`）
- **邊界聲明**：以上 FPS 與幀時間為 **CPU SwiftShader 軟體繪圖**結果，僅驗證幾何／繪圖呼叫／記憶體預算與自動降畫質機制正常運作，**不代表也不宣稱**實體桌面 GPU 或實機手機已達 60 FPS；目標裝置效能仍須於實機量測後另行記錄（可用 `node tests/ui/hq.mjs --benchmark` 重現 `2560 × 1440` 多畫質基準）。

---

### P2-4｜AOS 排程、交付、撤銷與財務回歸聯合核對

2026-12-29 更新見 [AOS Lite 聯合驗收盤點](AOS_LITE_P2_CLOSEOUT.zh-TW.md)。當日定時交付與補試去重已核對，實盤雙端全文與正式撤銷仍待驗。

> AOS 核對排程是否啟用、漏跑、補試、重複交付與撤銷。雙方對照同日同來源的本機及雲端結果，區分完整交付、部分交付及失敗。Monte Carlo 和財務計算驗證維持全量。

| 檢查項目 | 狀態 | 依據與範圍 |
| --- | --- | --- |
| 財務語意、PIT NAV、Monte Carlo 與同日同來源本機／雲端全文比對（合成全量回歸） | CI 全量通過（PR #519） | `Validate Performance Attribution`、`Quant & Risk Validation`、`Validation Gate`（`tests/test_aos_daily_monitor.py` 6 組同日同來源情境逐字比對、`tests/aos_cloud_daily.sql` 三角色逐一撤銷與舊票據隔離、PostgreSQL 16/17 拋棄式測試） |
| 排程漏跑、補試與重複交付診斷（合成故障注入＋唯讀查詢） | CI 全量通過（PR #516、#518） | `sql/aos_schedule_readback_v1.sql`、`tests/aos_schedule_diagnostics.sql`、`tests/aos_schedule_fixture.sql`（PostgreSQL 16/17 交易回滾驗證，未對正式環境注入故障） |
| 正式環境唯讀排程與交付對帳（`2026-12-29 18:52` 臺北，五個時段全數到點後） | 正式唯讀已核對（零私密欄位） | 對 Supabase 專案執行 `sql/aos_schedule_readback_v1.sql` 並對照 GitHub Actions：`cron_issues = {}`，五個排程（`09:15`、`16:30`、`17:05`、`18:00`、`18:35`）皆 `active = true`、`schedule_matches = true`、`runs = 1`、`cron_state = succeeded`；`morning_state = PRESENT`（`08:02:45` 寫入、`09:15` 核對通過）；`close_state = PUBLISHED`（`16:31:36`，Actions `#52482056861` 成功、`18:00` 補抓 `#52496394451` 去重成功）；`daily_state = DELIVERED`（`17:05:25` 首輪交付，`18:35` 補試 `#52502178601` 去重成功，`daily_reports = 1` 無重複交付） |
| 雲端手動研究＋四態風險提醒實機管線（PR #506/#508/#509/#512/#513/#515/#517） | 持有人實機已驗（2026-12-29） | 已安裝 `aos_cloud_tasks_v1`、`aos_cloud_task_worker_v1`、`aos_cloud_alerts_v1`、`aos_cloud_task_risk_v1`；實跑驗證逾時 `INTERRUPTED` 安全跳過、週六 NAV 修正後 `HOLDINGS` 交付（`#52460503599`）與最新 `HOLDINGS` 交付並寫入四態之一（`#52499902909`、`18:21` 臺北，私人正文、門檻與實際風險結果未匯入此紀錄） |
| 持有人私人環境之實盤日「本機自動／手動 vs 雲端定時日報」同來源全文對照與正式撤銷實測 | 待持有人私人環境確認 | 依 `AOS_PERSONAL_DAILY.zh-TW.md` 第 170 行，合成回歸不代替持有人私人環境之實盤全文比對與正式撤銷實測 |

---

## 2. 仍待 AOS 交付契約的 P1 項目（非 HQ 單邊可完成）
1. **真實核准與退回**：待 AOS 交付可操作項目、權限、版本與執行端回執契約；在此之前 HQ 維持唯讀，不接用模擬按鈕。
2. **真實會議與協作動畫**：待 AOS 交付同次任務之出席成員、會議起訖與交接／發言事件契約；無事件時維持「模擬會議」標示。
