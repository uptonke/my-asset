# O｜個人研究日報

## 啟動與閱讀

沿用 [N-4 本機持有人設定](HQ_AOS_LITE_ACCEPTANCE.zh-TW.md#n-4)。更新 HQ 及本機服務後，在 repo 根目錄執行下列命令。

```bash
PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner" --tw-close
```

1. 在私人終端機隱藏提示輸入持有人憑證。不要在螢幕分享、錄影或自動保存終端機輸出的環境操作。
2. 在支援目錄選取的桌面瀏覽器，進入「HQ → 設定 → 私人資產授權」，連接本機服務。確認 CIO、CRO、研究稽核各有「持倉」及「交易紀錄」的個人研究授權。既有有效授權可沿用。
3. 在「台股盤後分析」選「產生個人研究日報」並確認。私人終端機顯示報告。HQ 不顯示新聞內容、個股、金額或提醒細節。原本的「執行盤後分析」仍可獨立使用。
4. 報告只涵蓋當日台股及前一交易日。晨報採 Muse 摘要，全文留在 Muse。缺件或過期會標示，零則仍為已交付。若休市、行情未齊、驗證失敗、設定無效或授權撤銷，停止日報輸出。

## 個人風險提醒

台股權重的分母為收盤台股持倉市值，排除現金與其他資產。全數賣出仍計損益，不計入收盤權重。沿用[風險規則格式](HQ_AOS_LITE_ACCEPTANCE.zh-TW.md#如何啟用)，在 grants.sqlite 同層建立 `<投資組合代號>.tw-close.alerts.json`，權限 0600，使用未加交易所後綴的代號。禁止放進共用目錄或 repo。一般持倉的 .alerts.json 不套用至台股日報。未設定時仍列出曝險和情境，明示提醒未啟用。提醒只在本次報告中顯示。

下列為合成測試設定，無預設投資門檻。

```json
{"max_single_pct":80,"max_loss_twd_1pct":3,"bands_pct":{"2222":[20,40]}}
```

## 合成日報範例

取自 test_aos_close_research.py 的合成帳本、行情與晨報。數值僅供驗證。

```text
個人研究日報｜2026-07-13（臺北）
台股損益 TWD +33.30 · 收盤市值 TWD 429.30
最大正貢獻 1111（每檔 TWD +39.00）
最大負貢獻 2222（每檔 TWD -5.70）

一、Muse 國際新聞晨報
08:30（臺北） · 4 則 · 首則「合成利率消息」 · 來源查核受限
僅供市場背景參考，未推定新聞與個股損益的因果關係。

二、台股收盤行情｜TWSE、TPEx
加權指數收盤 23000.21 點
上市共 3 筆，缺收盤價 1 筆。有收盤價證券中成交量最高為 1112（1,000 股），收盤 8.10 元
上櫃共 1 筆，缺收盤價 0 筆。有收盤價證券中成交量最高為 2222（42 股），收盤 23.10 元
上櫃三大法人買賣超 -115 元

三、個人損益
台股盤後損益歸因（TWD）｜2026-07-09 → 2026-07-13｜TWSE、TPEx 與 Portfolio Terminal
CIO｜價格與買賣損益合計 +33.30
1111  +39.00
2222  -5.70
CRO｜收盤市值 429.30，負貢獻合計 -5.70，全體下跌 1% 情境減少 4.29
研究稽核｜逐檔重算與總額核對通過。
依已入帳買賣淨現金流與未還原收盤價計算。未調整除權息或分割，不含股利、出入金與非台股，非全帳戶報酬。

四、收盤持倉與風險提醒｜僅計台股，不含現金及其他資產
前2大持倉合計 100.00% · 集中度 HHI 0.7293
代號  股數  收盤價  市值（TWD）  台股權重  當日損益  單檔跌 1% 減少額（TWD）
1111  3.0  120.00  360.00  83.86%  +39.00  3.60
2222  3.0  23.10  69.30  16.14%  -5.70  0.69
風險提醒｜3 項超出範圍，0 項無法核對（持倉市值不含現金）
1111 持倉占比 83.8574%，高於上限 80%
1111 單檔下跌 1% 的減少額 TWD 3.6，高於上限 TWD 3
2222 配置 16.1426%，低於下限 20%
情境金額不代表損失機率。僅供研究，不構成交易指示。
```

## P

### 自動日報與通知

預設關閉。合併程式碼不會執行日報。使用者選擇啟用後，報告會自動印在私人終端機，請關閉錄影、螢幕分享及輸出紀錄。

1. 先用上方的 `--tw-close` 連接 HQ，在私人資產授權為 CIO、CRO、研究稽核各授予「持倉」及「交易紀錄」的「定期監控」，共六份。手動出報仍獨立要求「個人研究」授權。
2. 停止舊服務。僅在決定啟用時，於私人終端機執行下方命令並登入。HQ 改連這次建立的新目錄，便可在研究團隊狀態查看通知。HQ 關閉時本機排程仍可執行。

```bash
PYTHONPATH=scripts python3 -m aos.terminal_read "$HOME/aos-owner" --auto-daily
```

3. 保持電腦、持有人服務和登入有效。憑證不會自動更新。登入到期需重啟並重新登入。停止服務或電腦休眠期間無法送出通知。
4. 停用時按 Ctrl+C。回到手動模式時用 `--tw-close` 重啟。若需撤銷，在 HQ 撤銷定期監控授權。撤銷任一項阻擋後續排程讀取，重授後須重新啟動。保留原授權目錄與 grants.sqlite，避免遺失當日執行紀錄。

| 台北時間或狀態 | 行為 |
| --- | --- |
| 17:05 前 | 等待，不預讀持倉 |
| 17:05 至 18:34 | 當日首次執行。休市跳過，行情缺件或連線逾時排入補試 |
| 18:35 至當日結束 | 僅補試一次，晚啟動且尚未執行時直接作最後一次嘗試 |
| 已送出、晨報缺件或過期 | 今日不重送。缺少晨報會在報告及通知中標示 |
| 授權或驗證失敗、中斷、執行期間有持有人操作待處理 | 停止當次，不自動補送。先核對私人終端機，再決定是否手動出報 |

日報內容與個人風險門檻提醒僅在私人終端機顯示。異常會印出固定文字並發出終端機響鈴訊號，實際聲音取決於終端機設定。HQ 僅顯示同一服務當天的狀態，沒有手機背景推播。排程不補跑昨天的報告。手動出報不抵銷自動排程。

合成測試涵蓋正常交付、晚啟動、補試、重啟、工作中斷、休市、授權撤銷與資料異常。正式驗收仍需兩個交易日封存及有效持有人服務。回退時停止服務並還原本段程式，舊版不使用新增的本機 daily_runs 表。

## P-2

### 雲端個人研究日報

預設關閉。採用 [ADR 0037](../adr/0037-aos-cloud-daily.md)。正式建表、私人資料交由 GitHub 託管執行器處理、儲存日報、設定憑證及啟用排程均需另行核准。合併不會開通。原本的 HQ 本機授權、撤銷及通知只管本機。雲端版使用獨立的六份定期監控授權。

啟用前確認 N-2 兩個相鄰交易日的封存、Muse 晨報表、持有人對應表及已驗證的 Portfolio Terminal 快照。停用本機自動日報以免跨系統重複。以下步驟限核准後操作。

1. 以資料庫管理員套用 `sql/aos_cloud_daily_v1.sql`。在 GitHub 建立只限 main 的 Environment `aos-cloud-daily`，設定變數 `SUPABASE_PUBLISHABLE_KEY`。以密碼管理器產生 32 個隨機位元組，轉成 64 個小寫十六進位字元，存為該環境的 secret `AOS_DAILY_KEY`。不得使用持有人 JWT 或 service role。
2. 在私人環境對該 64 字元字串取 SHA-256（UTF-8、無換行），下方僅填摘要及已核對的持有人 UUID。只在私人 SQL Editor 執行。確認第一筆新增恰為一列。選配的 consent.rules 為前述台股門檻 JSON，未設定時不啟用門檻。雲端不讀本機設定檔。

```sql
begin;
insert into aos_daily.consent(owner_uid,key_hash)
select owner_uid,decode('<SHA256_HEX>','hex') from public.price_reader_owner_v105
where id=1 and owner_uid='<OWNER_UUID>'::uuid;
insert into aos_daily.scopes select agent,field from unnest(array['CIO','CRO','AUDITOR']) agent
cross join unnest(array['positions','transactions']) field;
commit;
```

3. 最後設定 GitHub **repository variable** `AOS_DAILY_ENABLED=true`。在 GitHub 開啟 Actions 失敗通知。臺北時間每日 17:05、18:35 觸發，實際起跑可能延遲。也可於當日 17:05 後在 main 手動觸發 AOS private daily research，仍受相同時段及去重限制。休市不讀取帳本、不新增日報。只有行情缺件或讀取逾時允許第二次嘗試。晚於 18:35 首跑僅一次。執行超過 15 分鐘視為中斷，禁止自動重送。
4. 持有人登入後可呼叫 `GET /rest/v1/rpc/aos_daily_latest_v1` 取得最新執行的 day、status、report。也可在私人 Supabase SQL Editor 查下列紀錄。請看日期，休市或未觸發時可能仍是上一期。在 Portfolio Terminal 登入後，進入 AGENT 的研究工作台，按「查看最新日報」。只顯示最近一次執行，缺件或失敗時不拿舊報告替代。日期按讀取當下的臺北時間判定，隔日可按「重新整理」。關閉、切換工作台或登出會清除畫面。私人內容不傳入 HQ。

```sql
select day,slot,started,status,report from aos_daily.runs
order by day desc,slot desc limit 2;
```

DELIVERED 為完整交付。PARTIAL 已存日報，晨報缺件或過期。RETRY 等待補試。UNAVAILABLE、BLOCKED、INTERRUPTED 或無法確認交付時，請核對授權、來源和執行紀錄。PARTIAL 及無法確認完整交付會使工作失敗以觸發 GitHub 通知。個人門檻明細僅在私人報告內。排程未被觸發時無法由該工作發送通知。

撤銷任一範圍可在 SQL Editor 執行 `delete from aos_daily.scopes where agent='CRO' and field='positions';`（依實際範圍調整）。重授時補回該列。全停或回退先刪除 `aos_daily.consent` 的授權列並清空 `aos_daily.scopes`，關閉 repository variable、取消尚在執行的工作並移除單用途 secret。保留 runs 及來源封存。必要時撤銷 anon 對 worker RPC 的執行權並還原 PR。再啟用時換新金鑰。

驗收時對照同一日、相同資料和門檻的本機手動報告，逐項核對損益、權重、風險及稽核結果。確認對外紀錄只有固定訊息，同日重跑不新增報告。合成驗證由 CI 執行，正式交付仍待授權與實測。

### Supabase Cron 切換

09:15 臺北時間直接執行 morning_private.deliver 的 check，結果寫入 morning_private.attempts。缺件仍由原通知端告警。保留 Muse 08:30 產製。外部檢查仍可另行執行。

1. 確認 main 已有兩份 workflow 的切換條件，Supabase Cron 使用 GMT，沿用已安裝於 price_sync_private 的 http 擴充。Vault 建立 AOS_GITHUB_DISPATCH_TOKEN，使用只限 my-asset 的 fine-grained token，Actions 讀寫權限。GitHub 此權限涵蓋該 repo 其他工作流，請設定期限並在到期前輪替。
2. 於時段外套用 sql/aos_cron_v1.sql，確認 cron.job 的五個工作。將 GitHub repository variable AOS_CRON_SOURCE 設為 supabase，停用原生 schedule 的執行工作，保留 workflow_dispatch。若未開通私人日報，排程不讀私人資料。原有 AOS_CLOSE_ENABLED 和 AOS_DAILY_ENABLED 仍各自控制執行。
3. 核對 cron.job_run_details、GitHub workflow_dispatch 的時間與結果和實際入庫紀錄。HTTP 成功僅證實受理，Actions 仍可能排隊。18:00 補抓與 18:35 補試沿用各自的去重檢查。
4. 回退時以 cron.unschedule 逐一移除 aos-close-primary-v1、aos-close-retry-v1、aos-daily-primary-v1、aos-daily-retry-v1，移除 AOS_CRON_SOURCE 並撤銷 token。晨報可獨立以 cron.unschedule('aos-morning-check-v1') 停用。

### P2 排程唯讀核對

在已安裝上述排程且可讀取稽核資料的管理端，直接執行 [aos_schedule_readback_v1.sql](../../sql/aos_schedule_readback_v1.sql)。無須安裝、建立 RPC 或授予 HQ 權限。預設查臺北今日，回查時可將 params 的日期運算式換成指定日期，例如 `date '2026-12-29' as day`。時間均為臺北時間，active 和 schedule_matches 只反映查詢當下的設定。

1. 逐一比對五個 Cron 工作的首次啟動時間與預定時間。NOT_DUE 表示尚未到點，NO_RECORD 表示已到點但無可見紀錄，應查排程異動及紀錄保留期。MULTIPLE 表示同一工作多次啟動，不能直接推論重複交付。
2. Muse 產製由外部排程負責。對照 morning_attempts 的 publish、check、repair 及 morning_stored。若同日兩次 PRESENT，先查 Cron 次數，再以請求 ID 對照 muse-brief 函式日誌。check 不會寫入晨報。
3. 盤後與日報另查 GitHub Actions 對應時段的 workflow_dispatch、工作結果和略過步驟。對照 market_close 的 PUBLISHED／NO_PUBLICATION 和 daily_slots 的交付狀態。空值代表沒有可見紀錄，不能據此判定休市。
4. daily_reports 只計目前持有人的定時日報，排除手動研究。首輪已交付時，補試工作成功且仍僅一份報告才符合去重預期。超過一份須查兩個時段。首輪 RETRY 時另核對第二輪結果。撤銷驗證與同日同來源全文比對需獨立證據。

查詢不含報告正文、門檻、持倉、票據或排程命令。回退只需移除查詢檔及本節。

### P2-2 異常與補試判讀

同一查詢分開列出排程和交付。僅供管理端查核，不會自動重送、變更授權或推播。

| 欄位 | 判讀 |
| --- | --- |
| cron_issues | 逐項列出工作不存在、停用、時間設定改變、到點無紀錄、重複執行或未成功的原始狀態。空物件只代表目前未發現排程異常。仍在執行時先查工作進度。 |
| morning_state | 09:15 前缺件為 BEFORE_CHECK，之後為 MISSING。多次檢查不算多次交付。 |
| close_state | 16:30 起未入庫為 AWAITING_CLOSE，18:00 起為 CLOSE_UNCONFIRMED。僅以實際資料列判定 PUBLISHED 或 NO_PUBLICATION。 |
| daily_state | 首輪要求補試時先顯示 RETRY_PENDING，18:35 起未見第二輪為 RETRY_UNCONFIRMED。實際補試結果加 RETRY_ 前綴，僅見第二時段則用 SECOND_SLOT_。已完成且沒有第二筆時沿用首輪結果。 |
| daily_state 異常 | DUPLICATE_REPORT 表示兩份定時報告，INCONSISTENT 表示交付狀態和正文存在與否不符。NO_DAILY_RECORD 需另核對交易日、授權與工作紀錄。 |

到點未確認仍可能在排隊。即使首輪已交付，也應另查補試排程與 Actions 紀錄。Validation Gate 以 PostgreSQL 16／17 的 close_disposable 在交易中套用合成故障、直接查詢上述 SQL，驗證後回滾。回退本段可還原查詢及對應 CI 測試，無正式資料庫變更。

### P2-3 撤銷與同來源全文核對

CI 在 close_disposable 執行 [雲端日報權限測試](../../tests/aos_cloud_daily.sql)。逐一移除 CIO、CRO、AUDITOR 的持倉或交易範圍，檢查領取、行情、晨報、帳本及完成操作均被拒絕。恢復範圍後，舊票據不能讀取帳本，中斷任務不能產出報告。另有讀取後撤銷、拒絕完成的案例。禁止在正式資料庫執行測試腳本。

[定時日報對照](../../tests/test_aos_daily_monitor.py) 使用同一臺北時點、兩日行情、晨報、合成帳本及提醒規則。本機由自動排程輸出，雲端由工作程式提交 finish。測試端依雲端 SQL 取用帳本欄位，僅排除本機另行寫出的通知；完整和部分交付逐字比對全部正文，缺行情、補試耗盡和損毀須同狀態且無正文。

實盤驗收仍須在持有人授權的私人環境，先確認兩端版本、估值及交易快照、行情封存、晨報版本與提醒規則一致。同日或相同報告標題不足以證明同來源。若缺少當次本機輸出或無法確認來源，登記未核對。只留核對日期、交付狀態及比對結果，不上傳正文或私人欄位。合成回歸不代表正式撤銷或實盤全文驗收。
