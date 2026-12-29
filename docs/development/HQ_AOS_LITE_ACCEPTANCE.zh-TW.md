# AOS Lite 與 HQ 驗收清單

三項分開驗收。A 通過後才能接 B。C 需要持有人身分驗證與可撤銷的授權服務。保留 [HQ 0.2.4](HQ_V024.md) 的 16 人編制、生活動畫與模擬決策隔離。

## A　JSONL 讀取器與回放

- [x] #382 CI 通過 `node --test tests/test_hq_aos_reader.mjs`。比對既有 Python 產生器與讀取器的正常、休市、來源格式錯誤、逾時結果，以及 TWSE 試跑首日的實際公開紀錄。
- [x] 驗證截斷、未知版本、跨 run、跳號或重號、錯誤來源序號、終止後追加、附件缺失、路徑越界與附件替換。未通過查驗時不交付簡報或部分投影。

[瀏覽器讀取器](../../assets/hq/aos-reader.mjs) 只接受單一公開監控任務。呼叫方式如下。

```js
const run = await readAosRun({ files, runId, pin });
```

`files` 為檔名到 File 或 Blob 的 Map。只讀 events.jsonl、事件引用的 response.json 和 brief.md。
由可信執行端獨立提供 runId 與完整 JSONL 的 SHA-256（pin）。產生端以 Python inspect_run 核對來源判讀及簡報重建，前端驗證事件、順序與原始位元組摘要。前端不重新計算金融資料。只用純文字顯示 brief。

每個 run 必須由序號 1 開始，依原順序連續遞增。回放按 runId 與 timeline 中的 seq 定位，僅在 RUN_COMPLETED 後顯示簡報。COMPLETED 另分 PUBLISHED、NO_PUBLICATION。FAILED 保留原因。已停機且前綴有獨立摘要時，缺少終止事件或末行截斷顯示 INTERRUPTED。截斷後仍使用原完整摘要會得到 DIGEST_MISMATCH。只有可信執行端確認仍在執行時才傳 observing=true。

## B　首位 LIVE 成員與狀態呈現

- [ ] 僅公開監控成員接收通過 A 的唯讀結果，其餘 15 位保留「模擬活動」文字及不同圖示。2D 清單、3D 名牌與詳情使用一致文字，不能只靠顏色區分。
- [ ] 「真實待命」需有有效連線且執行端確認閒置。營運支援可在休息區待命。另列最近一次結果、來源日期與最後同步時間。
- [ ] 「真實執行中」需有新鮮的執行端活動證據及相同 run_id 的 RUNNING 狀態。18:00 是臺北時間的目標擷取時刻，排程時間、模擬時鐘、歷史 PUBLIC_FETCH 或 REPLAY 不可觸發活動。
- [ ] 斷線或活動證據失效顯示「狀態未知」，摘要或附件錯誤顯示「資料不可驗證」。歷史資料標示「紀錄回放」。失敗、中斷與休市分開呈現，不覆蓋為一般成功。
- [ ] 任務動畫優先，待命不觸發會議，會議室無人時保持暗。桌機與手機各驗一組，每個主要狀態各一例。

### B 的本機操作

1. 在 repo 根目錄執行 `python3 -m aos.hq_monitor /tmp/hq-twse-session`，使用尚未建立的目錄。終端機等待指令，沒有自動排程。
2. 在支援檔案選取 API 的安全瀏覽環境開啟 HQ，從「成員」選 Sofia Diaz →「連接本機監控」，選擇剛建立的 hq.json。持有人自行指定可信執行端，檔案內摘要只驗證一致性。不可把不明來源的檔案當成可信來源。
3. 執行端每 3 秒更新一次。HQ 觀測到時間前進才標示 LIVE，超過 15 秒未更新即顯示狀態未知。模擬暫停、加速及跳時不影響判定。短任務可能直接顯示完成結果，事件清單保留開始和結束時間。
4. 終端機輸入 `index 2025-01-02` 或 `calendar 2025-01-23` 才會手動擷取。省略日期使用臺北當日。只有已驗證的同一 run 起始紀錄與有效連線能觸發真實執行狀態。輸入 `quit` 結束。HQ 不發送指令。
5. 行動裝置與不支援持續讀取的瀏覽器可用「開啟紀錄回放」選取已保存的 hq.json，僅顯示歷史。完整原始 JSONL、附件及獨立摘要保留在執行端。

CI 使用 `tests/test_hq_v025.mjs` 與 `tests/ui/hq.mjs` 驗證。回退可 revert 本次提交並停止本機程序，無部署或資料遷移。

## C　私人資產授權與撤銷

- [ ] HQ 提供「私人資產授權」入口。由已驗證的持有人查詢每位 Agent、投資組合、可讀欄位、用途、有效狀態、授權及最後核對時間。查不到時顯示「授權狀態未知」並禁止讀取。
- [ ] 同一範圍一次授權、持續有效。新增 Agent、資料範圍或外部模型傳輸分開取得同意。唯讀不包含寫入、下單或對外傳送。
- [ ] 提供逐項與全部撤銷入口。執行端每次讀取與排程前重驗。撤銷中暫停存取，收到服務端確認才顯示「已撤銷」，失敗顯示原因與重試入口。驗收須證明舊工作階段及排程無法繼續讀取。
- [ ] 模擬核准、瀏覽器快取和公開監控事件都不能充當授權。維持 HQ 現有網路限制，正式授權服務與身分驗證另行接入。

### C 的本機操作與驗收範圍

持有人限使用自己的 POSIX 帳號與可信的本機 HQ。服務信任該帳號及取得專用目錄讀寫權限的程式。請勿使用共用帳號、同步資料夾或不明網站。此階段只管理權限資料，正式身分驗證、真實持倉讀取與排程接線均待另行驗收。參見 [ADR 0020](../adr/0020-hq-local-owner-grants.md)。

1. 在 repo 根目錄執行 `python3 -m aos.owner_grants "$HOME/aos-owner" demo`。最後一個參數為投資組合代號，限英數、底線及連字號，最長 48 字元。服務在 repo 外建立持有人專用目錄及 grants.sqlite。再次啟動使用相同目錄及代號，已授權範圍持續有效，先前工作階段失效。
2. 在 localhost 的桌面 Chromium 開啟 HQ → 設定 → 私人資產授權 → 連接持有人服務。只選終端機印出的 hq-owner- 子目錄，切勿選上層目錄。不支援目錄讀寫的裝置無法操作。
3. 確認代號後選擇 CIO、CRO 或研究稽核、單一欄位及用途。個人研究限單次操作逐次查驗，定期監控另允許排程。相同範圍無須重複同意。各項均禁止外傳、下單與寫入。
4. 「撤銷」針對一項，「全部撤銷」涵蓋當前投資組合全部 Agent。收到回覆才確認結果。操作超過 6 秒或畫面超過 60 秒未核對，請重試查詢。若仍有效或顯示撤銷中，請再次撤銷。離開頁面或按 Ctrl+C 停止服務均不撤銷既有授權。
5. CI 執行 `python3 -m unittest discover -s tests -p test_aos_owner_grants.py` 及 UI Acceptance 的 `node tests/ui/hq.mjs`。桌面及手機尺寸使用合成代號和檔案 API 替身，分別驗證逐項及全部撤銷。實機目錄權限及正式持有人身分仍待確認。

## D　Portfolio Terminal 私人資料唯讀接入

本機候選版，使用 [ADR 0021](../adr/0021-aos-terminal-read.md) 的直接查詢方式。限持有人在可信的 POSIX 電腦及本機 HQ 使用。CI 僅使用合成資料。實際登入、資料庫 RLS、原生目錄選取與真實資產讀取仍待持有人驗收。

1. 使用 Python 3.11 及績效驗證環境的 numpy、pandas、exchange-calendars。於本機設定持有人 UUID `AGENT_OWNER_UID` 與 Terminal 既有公開金鑰 `SUPABASE_PUBLISHABLE_KEY`。勿使用 service role 或 secret key。
2. 從 repo 根目錄執行 `PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner"`。只在本機隱藏輸入提示提供持有人現有的 Supabase access token。不要貼到聊天、命令列、檔案或 CI。登入過期時用新 token 重啟。同一持有人及目錄保留授權，既有 demo 授權不會轉入。
3. HQ → 設定 → 私人資產授權 → 連接持有人服務，選取新印出的 hq-owner- 子目錄。核對 pt-1- 代號，選擇 Agent、單一欄位及用途並授權。按該項「驗證唯讀接入」才發送查詢。授權服務在本機記憶體中讀取帳本與估值歷史以交叉核對，僅輸出授權欄位給可信任的本機呼叫端。這次手動驗證直接丟棄欄位值，HQ 只收到是否通過。畫面不保留前一次成功狀態。
4. 最新一筆須為 v2 自動估值，估值日不得早於臺北最近已結束的週六，擷取時間不得在未來，且帳本沒有晚於估值截止日的紀錄。人工估值、過期、來源不一致或未登入時均停止交付。查詢失敗可重新核對授權。若同時操作遭拒或逾時，先重查，再重送撤銷並確認結果。
5. 可依 C 逐項或全部撤銷。驗收時應確認已撤銷項目無法再驗證，重新授權後舊識別碼仍失效。按 Ctrl+C 停止服務。回退前撤銷、核對、停止程序並 revert，保留授權資料庫。

CI 全量執行 Validate Performance Attribution（含 `python3 -m unittest discover -s tests -p test_aos_terminal_read.py`）、Validation Gate 與 UI Acceptance。讀取測試使用真實 NAV 產生器及驗證器，替代 HTTPS 和時鐘。HQ 桌面抽驗逾時後重查與撤銷，手機尺寸抽驗既有本機授權。

## E　三位 Agent 的持倉分析

1. 沿用 D 的持有人環境，執行 `PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner"`，在私人終端機登入。不要開啟錄影、終端紀錄或螢幕分享。
2. HQ → 設定 → 私人資產授權，連接本次工作階段。確認 CIO、CRO、研究稽核各有一份「持倉 · 個人研究」有效授權。按「三位 Agent 分析持倉」並確認。授權不完整時會列出缺少的成員。定期監控或其他欄位無法替代。
3. 在啟動服務的終端機查看估值日、行情截止日、CIO 的持倉市值與權重、CRO 的集中度及研究稽核重算狀態。HQ 僅接收完成狀態與授權識別碼。終端機的回捲緩衝區可能保留已顯示的內容。
4. 撤銷任一成員的授權後，不得再次執行。重授後須使用新的授權識別碼。若登入失效、資料不完整、空倉或重算不一致，應停止輸出。操作逾時後先核對終端機及授權狀態。

依 [ADR 0022](../adr/0022-aos-holdings-analysis.md) 使用本機確定性計算，無模型呼叫。驗收依據為 Validation Gate 的 `test_aos_orchestrator.py`、`test_aos_owner_grants.py`，Validate Performance Attribution 的 `test_aos_terminal_read.py` 及 UI Acceptance 的 `tests/ui/hq.mjs`。合成案例無法代替登入及真實持倉驗收。回退時停止服務、保留授權庫並 revert 本段變更。

## F　個人持倉研究報告

沿用 E 的「三位 Agent 分析持倉」。同一次操作從同一份已驗證快照產生報告，不必另授現金、交易或 NAV 權限。只有啟動服務的私人終端機顯示報告。HQ 沿用原有完成狀態，不接收正文。未增加儲存、排程、模型呼叫或主動提醒。

- **CIO** 列出來源、估值日、行情截止日、臺北擷取時間、最大持倉及各計價幣別的市值與占比。所有金額均為新臺幣，分母為不含現金的持倉市值。各市場實際報價日可能早於行情截止日。
- **CRO** 用 HHI 的倒數表示相同集中度的等權持倉檔數。此數值只反映權重分布，未估計相關性。每列另試算只有該檔價格下跌 1%、匯率與其他價格固定時的市值減少額，列為正數。情境沒有發生機率，也不代表對未來報酬的估計。
- **研究稽核** 以十進位逐檔重算，核對幣別加總、總市值平方除以各檔市值平方和，以及原市值減去原市值的 99%。沿用 ADR 0022 的相對容許誤差。核對通過後才格式化，正數小於顯示單位時以小於符號表示。

**合成示例**　若 A、B、C、D 市值依序為 5,000、3,000、1,500、500 元，前三大合計占 95%。HHI 為 0.365，相當於 2.74 檔等權持倉。若只有 A 下跌 1%，持倉市值將減少 50 元。若只有 D 下跌 1%，則減少 5 元。

CI 由 Validation Gate 執行 `python3 -m unittest discover -s tests -p test_aos_orchestrator.py`，由 Validate Performance Attribution 執行 `python3 -m unittest discover -s tests -p test_aos_terminal_read.py` 及原有完整績效測試。驗收涵蓋單檔、並列、多幣別、順序、極小部位、篡改計算及輸出隔離。回退可停止服務並 revert 本段提交，保留 E 的授權與讀取流程。

## G　個人持倉風險提醒

每次在 HQ 按「三位 Agent 分析持倉」，本機服務核對全部授權並重讀提醒設定。只有 F 的全量重算通過後，私人終端機才會在報告開頭列出超出範圍及無法核對的項目。提醒只涵蓋當次快照。沒有背景排程、外部通知、雲端政策變更或交易操作。

### 如何啟用

在 D 使用的授權根目錄（例如 `$HOME/aos-owner`）建立 `<投資組合代號>.alerts.json`。以 HQ 顯示的完整 `pt-1-…` 代號替換檔名中的佔位字。設定檔與 grants.sqlite 同層，禁止放入 repo 或 HQ 共用的 hq-owner- 子目錄。使用持有人自己的 UTF-8 一般檔案，權限設為 `0600`。

以下是合成測試範例，沒有預設門檻或建議配置。可只保留需要的規則，至少保留一項。

```json
{
  "max_single_pct": 20,
  "max_top_three_pct": 90,
  "max_hhi": 0.3,
  "max_loss_twd_1pct": 25,
  "bands_pct": {"C": [10, 12], "D": [8, 12]}
}
```

| 規則 | 單位與判讀 |
| --- | --- |
| max_single_pct | 逐檔檢查持倉權重上限，0 至 100，20 表示 20% |
| max_top_three_pct | 最大三檔的合計權重上限，0 至 100，未滿三檔時計入全部 |
| max_hhi | 持倉權重平方和上限，0 至 1 |
| max_loss_twd_1pct | 各檔單獨下跌 1% 時的市值減少額上限，以非負新臺幣金額表示 |
| bands_pct | 按報告上的標的代號指定配置區間，依序為下限與上限，0 至 100。未找到的代號列為無法核對 |

個人研究的分母為不含現金的持倉總市值，與含現金的正式配置政策分開。所有判定使用顯示前的數值，與界線相等或相對差異在 1e-12 內均視為未越界。同一部位可同時觸發不同規則。以 F 的合成持倉代入範例，單檔占比及假設損失各觸發兩項，前三大與 HHI 各一項，C 高於上限、D 低於下限，合計八項。

檔案不存在時顯示「未啟用」。格式錯誤、重複鍵、未知規則、符號連結或權限不符會在查詢持倉前停止。修正檔案後重新分析即可。將檔案移出該檔名可停用提醒。設定與結果均不寫入 HQ 回覆。

Validate Performance Attribution 完整執行 `python3 -m unittest discover -s tests -p test_aos_risk_alerts.py` 與 `python3 -m unittest discover -s tests -p test_aos_terminal_read.py` 及既有財務回歸。回退可停止服務並 revert 本段提交，保留本機設定與授權庫。

## H　任務、成果與審閱契約

[HQ 0.3.1 串接文件與驗收案例](AOS_HQ_TASK_CONTRACT_V1.zh-TW.md)提供三種合成任務、進度、成果與證據查驗、核准或退回回執及歷史回放。只限模擬。Sofia 沿用 AOS_RUN_EVENT_V1，私人持倉仍走 E 至 G 的持有人服務。真實派工、持有人核准及 HQ 畫面串接尚未啟用。

## I　Gemini Lite 真實模型接入

[ADR 0024](../adr/0024-aos-gemini-lite.md) 的候選程式只讓持有人手動驗證一份公開合成 NAV 查詢計畫。v3 瀏覽器版已通過持有人連線驗收，詳見下方 I 補充。私人持倉、HQ 派工、排程、交易與寫入權限均維持原狀。

| 操作 | 預期結果 |
| --- | --- |
| `python3 -m aos.gemini_lite` | 完全離線，列出固定模型、請求及 payload 的 SHA-256 |
| `python3 -m aos.gemini_lite --check` | 部署後透過 Supabase Auth 核對持有人，核對兩份摘要並顯示金鑰是否已設定。零次 Gemini 請求，無法驗證金鑰是否可用 |
| `python3 -m aos.gemini_lite --generate` | 另行授權付費後才使用。每次最多送出一份固定請求至 gemini-3.8-flash，30 秒逾時，不重送。AOS 驗證成功顯示 PLAN_VALIDATED_OFFLINE、計畫摘要與 token 用量，未提供的用量與實際帳款保留 null |

部署須另行授權，僅部署 `aos-gemini-lite` 並一併打包相鄰 planner 的模組依賴，保持 JWT 驗證開啟。沿用 Supabase 內建 URL、anon key 與既有 `AGENT_OWNER_UID`。Lite 只讀現有的 `GEMINI_API_KEY`，無須新增 Secret，無金鑰時仍可驗證持有人並回報停用。遠端操作在本機設定 `SUPABASE_PUBLISHABLE_KEY`，於互動式終端機隱藏輸入持有人 access token。不要將 token 放在命令列、聊天或 CI。

閘道只接受固定輸入，拒絕其他模型、任意提示詞和非持有人。AOS 依 AOS_PROVIDER_V010 和 AOS_PLAN_VALIDATOR_V031 複核計畫，實際工具執行次數為零。Lite 與 AGENT 共用供應商配額與帳單。AGENT 代理的每日及每月次數限制僅適用於該代理，Lite 無跨請求次數上限，重複操作可能重複計費。逾時或回應未通過驗證時，先查供應商用量。Lite 結果不能用於正式版付費驗收。

離線回歸由 Validation Gate 執行 `node --test tests/test_aos_gemini_lite.mjs` 和 `python -m unittest discover -s tests -p test_aos_gemini_lite.py`。另須在授權部署後核對停用狀態、持有人與非持有人、模型版本及真實回應。無資料庫遷移。回退可 revert 本段提交，若已部署則單獨停用 Lite 函式，或在未設定專用金鑰時回復 v1。保留共用金鑰，以免中斷其他服務。

## J　私人研究團隊 LIVE 狀態交接

沿用 E 至 G 的本機持有人服務及授權流程。只有 TerminalSession 在已選取的 hq-owner 目錄原子更新 `dept.json`。這份本機快照不可上傳、存入 repo 或作為授權依據。Sofia 的 AOS_RUN_EVENT_V1 與 H 的模擬成果分開處理。

HQ 在持有人服務連線驗證後，為每次連線建立一個讀取器。每秒依序取得最新 File，不重疊查詢。讀取失敗傳入 null，斷線時清除畫面及讀取器。以下函式由 HQ 畫面呼叫，畫面串接另由 HQ 負責。

```js
import { createDeptReader } from './aos-dept-status.mjs';

const read = createDeptReader();
async function refresh(directory) {
  const file = await directory.getFileHandle('dept.json').then(handle => handle.getFile()).catch(() => null);
  return read(file);
}
```

AOS_DEPT_STATUS_V1 固定 dept 為 research。stream 是獨立隨機連線識別碼，seq 每次更新遞增。updated_at 與 changed_at 分別是更新與階段切換的 Unix 毫秒時間。待命每 3 秒更新。三份授權通過後才建立新的 run_id。重啟服務需重新連線。檔案為 UTF-8 緊湊 JSON，最多 1024 bytes。

| phase | HQ 顯示 |
| --- | --- |
| STANDBY | 持有人服務待命，run_id 為 null，不能據此認定已授權 |
| PREPARING | 正在準備資料，三位均未開始 |
| CIO、CRO、AUDITOR | 僅 active 指定的 Noah、Aria 或 Ravi 顯示執行中 |
| REPORTING | 複核已通過，正在產出本機報告 |
| COMPLETE | 團隊待命，顯示最近完成時間 changed_at，正文留在終端機 |
| BLOCKED | 本次受阻，不沿用舊成果，不揭露錯誤內容 |

讀取器輸出 state、active 與已驗證欄位。首筆、缺檔、過期逾 15 秒、未來時間、格式錯誤或序號倒退時只回傳 UNKNOWN 與 active=null，立即清空舊狀態，禁止切回模擬。觀察到同一連線時間前進才可標示 LIVE。快速任務可直接看到終態，不補演動畫。撤銷後清除最近任務。此為本機確定性分析，未呼叫 Gemini。

CI 執行完整持倉、協調器、風險提醒及財務回歸，另跑 `node --test tests/test_aos_dept_status.mjs`。回退時停止本機服務並 revert 本段提交，保留授權庫。無資料庫遷移。

### I 補充　Portfolio Terminal 手動驗收

已部署 #451 合併提交 `0be8ce4ff8e1fc74c71e7a81d8f020faa809019c` 的 v3，保持 JWT 驗證。持有人手機畫面確認 Gemini 3.8 Flash 連線成功、合成計畫核對成功並回報 378 tokens。Supabase 紀錄有兩筆成功 POST，與核對及生成流程相符。用量來自畫面，無實際帳單證據。未保存截圖。

登入 Portfolio Terminal，開啟 AGENT → 量化解讀與歷史審查 → AOS Lite → Gemini 連線測試。服務先驗證持有人與固定公開請求的兩份摘要。取消、金鑰停用或核對失敗均不送出模型請求。確認後才送出一次，可能計費，與 AGENT 共用供應商額度，未套用 AGENT 代理的日、月限制。模型固定為 Gemini 3.8 Flash，與 CRO 選單無關。

通過時顯示「連線成功」及供應商回報的總 token 數或「未回報用量」。網頁核對單步計畫及其摘要。未取得有效結果時先核對供應商用量，勿直接重送。登入權杖只用於呼叫既有 Supabase 專案，不需複製。結果不存檔，無持倉外傳或工具執行。正式付費驗收及 Python 計畫准入仍各自獨立。

離線證據由 Validation Gate 與 UI Acceptance 使用合成回應檢查，本次驗收限於 Lite 網頁連線與合成計畫。回退可還原 v2 函式並 revert 本次介面變更，保留共用金鑰。

### K　董事長室本機待閱與受阻狀態

沿用 J 的本機持有人服務，在 HQ 設定連接私人授權目錄。開啟董事長室的本機研究入口，或進入「待核准 → AOS 審核」。可核對私人授權，研究內容只在本機終端機顯示。

- 三人研究通過複核並成功輸出報告後顯示待閱 1 件。研究受阻時只列受阻 1 件。這兩種狀態會亮起董事長室標記。
- 待命或執行中均為兩項 0 件。只保留目前服務最近一次研究，下一次研究取代前一次，撤銷回到待命。閱讀不會消除提醒。
- HQ 將 inbox.json 與 dept.json 的服務、研究、狀態時間及階段配對。舊服務缺檔、資料不符、斷線或心跳逾 15 秒顯示未知並熄燈。
- 本機待閱與模擬核准分開計數。沒有真實核准、退回、已讀回執或持有人事件。勿上傳本機目錄。

CI 使用合成資料驗證本機輸出、配對拒絕、受阻、撤銷、待閱與授權導覽。可重跑 `python -m unittest discover -s tests -p 'test_aos_terminal_read.py'`、`node --test tests/test_hq_v051.mjs` 和 UI Acceptance 的 `node tests/ui/hq.mjs`。回退時停止本機服務並還原本段提交，保留授權庫，不需資料遷移。

### L　量化研究部 LIVE

在已登入並載入私人報告的 Portfolio Terminal，進入「金融計量研究」，按「開啟 HQ 量化研究部」。允許新分頁並保留原分頁。HQ 會直接開啟 2F 量化研究部。HQ 首次連線時，由終端機自動載入有效期內的計量明細。已有明細或正在讀取時共用原結果。若載入失敗，停止分享再重新開啟即可重試。按「停止分享」即可中斷。

- LIVE 表示目前與終端機連線。時間採臺北時間，顯示已載入報告的產出時間。沒有引擎即時進度或個別人員事件，Ivy、Nico 的活動與待核准數字仍標示為模擬。
- ECON 顯示基礎報告時間、GMM 定價檢定和 Fama–MacBeth 研究狀態。全球股票日期與台幣報酬核對出現 CHECK，或持倉組合每週 Dietz 簡單報酬的 ACF 出現引擎已標記的 Holm 顯著落後期時，提示待查。未載入明細或缺少診斷時不推定通過。
- Monte Carlo 使用模組原始產出時間。保留結果只接受同一基礎及估值日，區分研究結果、部分完成、受阻與本期缺件。過期資料不顯示結論。
- 每 4 秒向同源終端機分頁讀取一次狀態。15 秒失聯、持有人登出、報告替換或離開頁面即停止。兩類報告各採 7 日顯示期限，報告均無有效期內的結果時顯示過期日期，移除 LIVE。斷線即清除結果。這些期限只用於 HQ 介面。
- 自動載入使用原計量明細 RPC，每次分享最多發出一次，四秒更新只在分頁間傳遞狀態。Monte Carlo 取自目前主報告，僅在 BASE 或 ECON 未包含模組且無模組紀錄時顯示尚未計算。無法判定時保留缺件提示。不觸發模型、分享持倉與估計數值、寫入帳本或變更權限。未新增私人資產讀取授權。

CI 以合成資料執行 `node --test tests/test_hq_v053.mjs`、UI Acceptance 桌機連線與手機中斷抽樣、完整財務回歸和 `python -m unittest discover -s tests -p 'test_monte_carlo_*.py' -v`。部署後另由持有人確認實際報告、停止分享及重新連接。回退可還原本段提交，無資料遷移或後端部署。

### M　總體經濟研究部晨報

在 HQ 點選 2F「總體經濟研究部」。桌面支援檔案選取器時按「連接 macro.json」，每 30 秒唯讀更新。手機或單次查看使用下方檔案欄位，標為回放。只有連接中的當日有效狀態會點亮部門。成員仍為模擬。中斷連線或離開頁面即清除。

來源是「整理國際新聞晨報」已完成的結果。核對時排程為臺北每日 09:00。現有排程不會自動把結果寫到 HQ。取得該次 latest_result 物件後，在本機執行以下命令，兩檔均放在 repo 外。每次晨報更新時替換同一路徑的狀態檔。

```sh
node aos/macro_brief.mjs ~/brief/latest_result.json ~/brief/macro.json
```

輸入包含 UTC completed_at、content_text、content_truncated 和 is_failure_message。後兩者都須為 false。轉換器核對臺北日期、兩分類、逐項欄位和總覽，只有明示無符合事件才接受空分類。兩分類各自排序，故顯示首則，未推論全日最高影響。查核受限提示隨摘要保留。當日零則與尚無今日晨報分開。跨臺北午夜清除舊標題，未來時間或無法核對的檔案不亮燈。狀態僅代表本機檔案內容，沒有新聞真實性認證。

CI 執行 `node --test tests/test_hq_v054.mjs` 及 UI Acceptance 桌面連線與手機回放。回退可還原本段提交並中斷讀取，無資料遷移。排程自動交付、模型分析和 AOS 事件另行接入。

### M-2　Muse 晨報摘要交付

依[交付合約與撤銷步驟](MUSE_MORNING_DELIVERY.zh-TW.md)，Muse 在臺北時間 08:30 產出晨報後送交摘要。09:15 只檢查缺件，缺少時才補送已有成品或告警。AOS 不產製晨報，不呼叫 Gemini。登入終端機後從「HQ 晨報」查看當日狀態。正式建表、發證、部署與排程另待核准。

## N-4

沿用 D 的本機持有人環境，更新 HQ 和本機服務後執行以下命令。

```bash
PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner" --tw-close
```

1. 在支援目錄選取的桌面瀏覽器，開啟「HQ → 設定 → 私人資產授權」，連接本次服務目錄。確認出現「台股盤後分析」。若仍顯示一般持倉分析，先核對版本與啟動旗標。
2. CIO、CRO、研究稽核各需「持倉」和「交易紀錄」的個人研究授權。缺任一項時按鈕停用。僅在同意後逐項授權。開啟面板不會讀取帳戶。
3. 按「執行盤後分析」並確認。休市、兩日資料未齊及驗證受阻須分開辨識。成功後確認兩個交易日及三個完成狀態。逐檔損益、負貢獻與下跌情境只在私人終端機查看。重新核對或逾時後不保留上次結果。
4. CI 以合成資料抽驗桌面完成及手機缺授權版面。手機案例模擬目錄介面，不代表手機瀏覽器支援本機連線。真實驗收另需兩個相鄰交易日行情、有效 v2 帳本基準與持有人登入。

回退方式見 [ADR 0033](../adr/0033-hq-close-panel.md)。
