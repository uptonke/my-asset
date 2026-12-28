# P1 個人風險提醒讀取契約

本機持有人服務沿用既有授權及同一份研究稽核結果。僅一般持倉分析及本機台股日報（手動或既有自動模式）產生狀態。前者只核對本次持倉，後者只核對台股收盤持倉。兩者均不含現金。請以「本次研究」標示範圍。單純盤後歸因、雲端日報及模擬活動不提供這個狀態。

## 唯一輸出

持有人已選取的本機命令目錄內，與 dept.json 同層的 risk.json。服務完成稽核、私人終端機輸出及最後一次授權核對後，先原子替換 risk.json，再發布 COMPLETE。檔案僅限持有人，UTF-8 無 BOM，最多 512 bytes。以下為合成範例，實際檔尾無換行。

```json
{"version":"AOS_RISK_STATUS_V1","stream":"f6987abf-6d45-43a6-8a58-d54fe2a668db","run_id":"608b8a77-9e68-4a12-90ae-4b1032cba765","changed_at":1798556400000,"day":"2026-12-29","status":"ALERT"}
```

固定六鍵、上述順序、緊湊 JSON。stream、run_id 為部門框架的 UUID v4，changed_at 為 COMPLETE 的 Unix 毫秒，均須逐值相符。day 為研究執行日（Asia/Taipei），須同時符合開始日、完成日、讀取日及日報日期（若適用）。心跳不更新研究日期或完成時間。

| status | HQ 可顯示 | 判定 |
| --- | --- | --- |
| DISABLED | 未啟用 | 有可核對持倉，未設定該報告的提醒規則 |
| NORMAL | 正常 | 已設定的規則全部可核對且未觸及 |
| ALERT | 有提醒 | 至少一項超界，即使另有項目無法核對仍優先提示 |
| UNVERIFIED | 無法核對 | 有未能核對項目且無已知超界，或收盤無台股持倉 |

## HQ 接入順序

1. 沿用本機目錄及既有授權連線。用同一個 createDeptReader 實例讀 dept.json，等到心跳前進。只將其已確認的回傳值當作 dept，不能傳原始 JSON。完成時 phase 為 COMPLETE，state 為 STANDBY。
2. 每輪重新取檔，呼叫 `await readRiskStatus(file, dept)`（[AOS 讀取器](../../aos/risk_status.mjs)）。只回傳四個列舉值之一或 null。缺檔、讀檔失敗、過期、未確認、未知版本、重複鍵、額外欄位、錯誤型別或綁定不符一律清空。null 不可當作正常或未啟用。不得顯示原始檔案或錯誤文字。
3. 非同步讀取完成時再核對連線、授權、最新 stream、run_id、changed_at 及日期，丟棄已失效的讀取。心跳超過 15 秒、時間倒退、臺北跨日、離線、換目錄、登出、撤銷發起或失去授權時立刻清空並取消舊讀取。斷線後重建讀取器，重新等候心跳。禁止快取或從歷史還原。
4. 服務在新研究、受阻、撤銷及正常結束時清除舊檔，跨日由下次心跳清除。意外停機可留下檔案，單檔無效。規則修改在重新分析時生效。授權以持有人服務為準，狀態檔不授予權限。
5. HQ 維持 connect-src 'none'。僅導覽至既有私人終端機，禁止傳遞金額、標的、門檻、件數、識別帳號、規則檔路徑、私人正文或命令參數。沒有網路讀取、背景派送、核准或交易操作。信任邊界沿用 [ADR 0020](../adr/0020-hq-local-owner-grants.md)。

## 離線驗證

在已安裝 repo 依賴的環境執行。CI 使用 Validate Performance Attribution 的完整回歸。

```sh
python -m unittest discover -s tests -p test_aos_terminal_read.py
python -m unittest discover -s tests -p test_aos_close_research.py
python -m unittest discover -s tests -p test_aos_risk_alerts.py
python -m unittest discover -s tests -p test_aos_daily_monitor.py
node --test tests/test_aos_dept_status.mjs
```

回退時停止本機服務，還原此變更並重新連線。保留原有授權庫及規則檔。
