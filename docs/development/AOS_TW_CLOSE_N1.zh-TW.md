# N-1 台股盤後報

AOS 以官方日曆判斷休市，按台北交易日核對上市、上櫃盤後資料。獨立於 Muse 晨報、PRICE 與持倉分析。僅處理公開資料，不呼叫模型，不寫入 Supabase，不更新 HQ。

## 操作

合併後在 GitHub Actions 選 AOS Taiwan market close，從 main 手動執行。建議台北時間 18:00 後操作，成功可下載 tw-close，保存三天。沒有自動排程。亦可用 Python 3.11 在新目錄執行。

```sh
python -m aos.tw_close fetch /tmp/tw-close
python -m aos.tw_close verify /tmp/tw-close <SHA256>
```

將第二行的 `<SHA256>` 換成首次擷取輸出的 manifest.json 摘要，獨立保存。解壓縮後指定含 manifest.json 的目錄即可離線驗證。可於 fetch 增加 `--day YYYY-MM-DD` 核對預期日期。TWSE 盤後改接證交所官網 RWD `MI_INDEX`（依日期參數查詢），TPEx 仍為最新快照 OpenAPI，未提供當日資料時不改用前一交易日。

每來源獨立使用 PUBLIC_FETCH、AOS_RUN_EVENT_V1、事件與附件 SHA-256。批次清單固定交易日、來源順序、run_id、各份事件摘要及總報告摘要。回放重算每份來源報告與總報告。未完成的批次沒有可驗收的清單。僅靠工作目錄內的摘要無法證明來源真偽。

## 報告範圍

- TWSE 年度日曆明確休市或僅交割時，僅輸出休市說明。平日未確認休市仍須所有資料同日才出報。
- TWSE RWD `MI_INDEX`（`type=IND`）取發行量加權股價指數收盤點數；TWSE RWD `MI_INDEX`（`type=ALLBUT0999`，每日收盤行情表）與 TPEx `tpex_mainboard_quotes` 遍歷所有回傳證券，含 ETF。以有收盤價者按成交股數取最高，平手取代號字典序較大者。列出缺價筆數，缺價不補零。筆數僅代表來源實際回傳範圍。
- TPEx tpex_3insti_summary 使用上櫃三大法人合計列，以買進減賣出核對淨額（新臺幣元）。不重複加總子項，也不代表全台股。
- 每來源最多 2 MiB，固定 HTTPS 網址，禁止轉址，間隔 3 秒。逾時、連線中斷及指定暫時性 HTTP 錯誤最多重試兩次，退避 5、10 秒。Retry-After 超過 120 秒或無法解析時停止，403 立即停止。未發布、混日、重複代號、異常及來源失敗均阻止總報發布，命令非零退出。限流與可用性仍視執行環境而定。

## 驗收與回退

Validation Gate 執行 test_aos_tw_close.py 與原監控器回歸。合成案例涵蓋成交量、缺值、買賣超符號、日期、來源失敗、退避、截斷與附件替換。正式自動排程、雲端儲存、外部告警及 HQ 整合另行處理。停用手動工作流或回退此 PR 即可，無資料庫遷移。
