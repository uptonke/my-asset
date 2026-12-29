# HQ P1 真實研究派送與當日歷史

建議 1.0 納入已授權的本機研究派送與當日歷史。合成任務、真實核准／退回與會議事件各自獨立。真實研究不接受合成 ASSIGN、REVIEW、自由文字、指定模型或交易命令。

## 派送

沿用 [持有人服務](HQ_AOS_LITE_ACCEPTANCE.zh-TW.md) 和 [HQ 既有 request](../../assets/hq/grants.mjs)。由持有人手動按一次，取得目前連線的 nonce，產生新的 crypto.randomUUID() 作為 id，依原有六秒有效期寫入 request.json。保留 action=analyze、portfolio、expires、targets 與現有欄位限制。每組授權需 CIO、CRO、AUDITOR 三份相符的有效 ID，不能沿用舊授權。不得在歷史中保存命令、nonce、授權 ID 或回覆。

| kind | 既有服務與參數 | 來源 |
| --- | --- | --- |
| HOLDINGS | 一般模式，targets 為 positions | 手動 research |
| TW_CLOSE | --tw-close，另附 transactions 三份授權，daily 省略或 false | 手動 research |
| DAILY | 同上且 daily=true | 手動 research 或既有 --auto-daily 的 monitor |

手動命令通過授權後，以 id 對應 request_id，建立獨立 run_id。服務於該連線記住已受理的手動 ID，即使歷史已清空或移出視窗，重送仍拒絕且不再查詢。自動日報使用 null request_id。授權前拒絕不建任務。逾時先查原 ID，不自動補送或把未確認顯示為成功。重啟後無跨連線去重保證。

## 唯讀歷史

本機服務在原目錄原子替換 tasks.json。以下為合成範例，UTF-8 緊湊格式，最多 8192 bytes，固定鍵序，檔尾不含換行。

```json
{"version":"AOS_TASK_HISTORY_V1","stream":"f6987abf-6d45-43a6-8a58-d54fe2a668db","day":"2026-12-29","tasks":[{"request_id":"415d5995-039b-494a-be4a-55dd8c8fe067","run_id":"608b8a77-9e68-4a12-90ae-4b1032cba765","kind":"HOLDINGS","started_at":1798556395000,"finished_at":1798556400000,"state":"COMPLETE"}]}
```

使用 [readTaskHistory(file, dept)](../../aos/task_history.mjs)，dept 只取自 createDeptReader 已確認的最新心跳。每輪重新取檔。讀取結果由舊到新，最多 20 筆。day 是臺北執行日期，時間為 Unix 毫秒。只有最後一筆可為 RUNNING，finished_at 為 null，進度看同一 run_id 的部門階段。COMPLETE 表示本機報告完成，不代表風險正常或獲得批准。BLOCKED 表示任務受阻。終態時間須等於該次部門終態的 changed_at。先前各筆只能標為歷史，不能觸發動畫、還原正文或授權操作。

缺檔、null、讀取例外、心跳超過 15 秒、切換目錄、跨臺北日、授權撤銷、連線失效或登出時立即清空並忽略在途讀取。回傳後再核對目前連線、授權、日期及最新部門階段。檔案分開寫入，若暫時不符就等待下一輪。服務跨日於下次更新清空，撤銷及正常退出移除檔案。意外停止可能留檔，單檔不得回放。HQ 維持 connect-src 'none'，不保存副本。歷史僅供可信任本機目錄當次連線顯示，沒有防竄改稽核或永久保存保證。

## 驗收與回退

Validate Performance Attribution 使用合成輸入。核對未授權、重複派送、執行中、完成、受阻、跨日、撤銷、容量、私密欄位拒收、排程來源及 Python 輸出與 JS 讀取相容性。

```sh
python -m unittest discover -s tests -p test_aos_terminal_read.py
python -m unittest discover -s tests -p test_aos_daily_monitor.py
python -m unittest discover -s tests -p test_aos_close_research.py
node --test tests/test_aos_dept_status.mjs
```

停止本機服務、還原變更並重新連線即可回退。保留原授權庫與設定，無需資料庫遷移。
