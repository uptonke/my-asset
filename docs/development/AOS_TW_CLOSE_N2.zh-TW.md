# N-2 台股盤後報自動交付

基準為 #472 合併後的 `2ee9e7ff2559f46c8abdabc1632ad1a0240d496c`。沿用 [N-1 行情契約與手動回放](AOS_TW_CLOSE_N1.zh-TW.md)。獨立工作流 `aos-tw-close-daily.yml` 不改動手動流程、Muse、HQ、私人資產或交易權限。合併後預設不執行交付。

## 時段與失敗處理

GitHub Actions 每日 UTC 08:30、10:00 觸發，對應台北 16:30、18:00；另提供受相同 `main` 與 `AOS_CLOSE_ENABLED == 'true'` 保護的 `workflow_dispatch` 手動觸發（預設 `primary`，亦可選 `retry`），以因應排程延遲。兩輪及手動觸發共用併發群組。實際開始可能延遲。以台北當日為準，跨日後禁止提交前日資料。

| 輸入 | 行為 |
|---|---|
| 已有 PUBLISHED 或 NO_PUBLICATION | 跳過全部行情請求 |
| 查無紀錄 | 重新完整擷取同日資料，避免混用不同輪次 |
| 證交所日曆確認休市 | 保存休市說明，略過行情 |
| 16:30 來源未齊 | 記錄原因，等待 18:00 補抓，不寫入不完整結果 |
| 18:00 來源仍未齊 | 工作失敗，發出 Actions 錯誤註記 |
| 連線、回放或入庫回讀失敗 | 當輪即告警。查詢不明時不擷取或盲寫 |

告警使用 GitHub Actions 失敗通知及工作摘要。接收者須在 GitHub 開啟適用的 Actions 通知，尤其是最後修改排程的帳號。未配置第三方推播。工作流若未被 GitHub 觸發，無法自行告警。兩次都失敗時不會將舊行情標示為今日報告。

## 儲存與權限

`aos/close_delivery.py` 在公開擷取步驟不接收資料庫憑證。寫入前依清單 SHA-256 重新驗證來源、日期、事件、附件與報告，僅打包允許的檔案。私有 schema `aos_close.reports` 按日期保存首份有效報告、清單、回放 ZIP、摘要及入庫時間。提交後比對狀態與清單、ZIP 兩份 SHA-256。若已有不同批次則不覆蓋，回讀不符時告警。每日一列，未啟用自動清除。

僅信任受保護的 main 工作流執行 N-1 財務驗證。資料庫核對日期、狀態、清單、報告雜湊與來源數，無法獨立判定外部行情真偽。資料庫角色無直接資料表讀寫權，僅可透過 today 和 store 兩個函式檢查及交付當日結果。

## 另行授權後啟用

1. 由資料庫管理者套用 `sql/aos_tw_close_v1.sql`，確認專用角色 `aos_close_writer` 未繼承其他角色，沒有私人表或無關 RPC 的存取權。預設 NOLOGIN。由管理者以安全通道設定獨立密碼並開放登入，不得使用 postgres、service_role 或晨報憑證。
2. 建立 GitHub Environment `aos-tw-close`，僅允許 main。環境變數 `AOS_CLOSE_HOST` 填 Supabase Session Pooler 主機名稱，環境 Secret `AOS_CLOSE_PASSWORD` 填專用密碼。程式固定專案、5432、verify-full 與經 SHA-256 校驗的 Supabase Root 2021 CA（`aos/supabase-prod-ca-2021.crt`）。憑證驗證失敗時不得降級。
3. 確認 CI 通過及通知設定後，將 repository variable `AOS_CLOSE_ENABLED` 設為 `true`。觀察首輪入庫及 18:00 已交付跳過，核對 GitHub 摘要與資料庫當日紀錄。請勿刪除正式資料來測試告警。
4. 回退時先停用變數，取消在途工作，將專用角色改為 NOLOGIN 並撤銷環境密碼。保留既有報告和稽核證據。可回退程式，不影響 N-1 手動操作。

## 驗證

Validation Gate 執行離線案例及 PostgreSQL 16、17 隔離資料庫的跨日、重複寫入、權限及摘要驗證。首次 RED 為缺少排程模組。CI 不使用正式憑證。正式排程、TLS 連線與通知送達另行驗收。

```sh
python -m unittest discover -s tests -p test_aos_close_delivery.py
python -m unittest discover -s tests -p test_aos_tw_close.py
```

由獲授權管理者匯出 replay_zip 後，先比對 archive_sha256。解壓並使用 `python -m aos.tw_close verify 目錄 清單SHA256`，清單摘要以當次 Actions 紀錄為準。
