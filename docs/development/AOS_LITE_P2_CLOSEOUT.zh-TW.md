# AOS Lite × HQ 1.0 聯合驗收盤點

2026-12-29 臺北時間 18:50，基準 main `28afdac777b36714b3d7ae522c6778d381cd5c0d`。本次核對 AOS Lite 的研究交付與 HQ 交接，未簽署聯合驗收，也未變更[離線預覽版](AOS_V100_RELEASE.md)或正式模型准入條件。

## 已確認的範圍

| 項目 | 證據 | 判定 |
| --- | --- | --- |
| 晨報 | 12/29 08:02 寫入，09:15 Cron 和 09:16 muse-brief 各查一次，均為 PRESENT | 一次寫入、兩次檢查。未證實 Muse 於 08:30 準點啟動或缺件時能送達告警 |
| 台股盤後 | [16:30 首輪](https://github.com/uptonke/my-asset/actions/runs/52482056861) 16:31 入庫，[18:00 補抓](https://github.com/uptonke/my-asset/actions/runs/52496394451) 略過擷取和寫入 | 12/29 已發布，無重複寫入 |
| 個人定時日報 | [17:05 首輪](https://github.com/uptonke/my-asset/actions/runs/52487480187) 與 [18:35 補試](https://github.com/uptonke/my-asset/actions/runs/52502178601) 均成功，[唯讀核對](../../sql/aos_schedule_readback_v1.sql) 顯示 DELIVERED 且僅一份 | 當日正常交付與去重已驗。當日無需從失敗復原 |
| 手動研究與風險 | [#513、#515 契約](AOS_CLOUD_TASKS_V1.zh-TW.md) 已安裝，HOLDINGS 實際交付並寫入四態之一。[HQ #517](HQ_V0527.md) 已合併，[瀏覽器測試](https://github.com/uptonke/my-asset/actions/runs/52501077979) 通過 | 正式寫入與合成顯示分開核對。未推定所有任務種類與四態都已在實機出現 |
| 漏跑與復原 | [#518 PostgreSQL 16／17](https://github.com/uptonke/my-asset/actions/runs/52501634814) | 合成漏跑、失敗、重複、補試與中斷通過。唯讀診斷不發通知 |
| 撤銷與一致性 | [#519 PostgreSQL 16／17](https://github.com/uptonke/my-asset/actions/runs/52503781916) 及[財務 CI](https://github.com/uptonke/my-asset/actions/runs/52503781900) | 三角色各兩種範圍撤銷及重授、合成日報全文和失敗狀態通過。未動正式授權 |

## 剩餘驗收與分工

1. **AOS 與持有人**　依[日報驗收方法](AOS_PERSONAL_DAILY.zh-TW.md)在可信環境對照相同交易日、版本、兩日行情、帳本快照、晨報及提醒設定。當次本機正文或來源證據缺失時，另選可同步留證的交易日。記錄全文是否一致，不上傳正文。雲端日常運作不依賴本機。
2. **持有人與 HQ**　依[聯合清單](HQ_P2_ACCEPTANCE_V100.zh-TW.md)桌機與手機各抽一組，主要狀態各一例。核對真實登入、風險摘要、私人終端機導覽、停止分享及清除，補實機觸控與動態表現。正式撤銷演練另需授權，先確認本機或雲端範圍及恢復方式。
3. **AOS 先交契約，再由 HQ 接入**　真實研究核准／退回需綁定操作者、研究版本、冪等請求、過期及終態回執。[現有審閱契約](AOS_HQ_TASK_CONTRACT_V1.zh-TW.md)僅有合成範例。真實會議需同次任務的出席、起訖、交接與發言事件。兩項範圍待定，未納入前維持唯讀或模擬，研究審閱不授予交易權。
4. **公開試跑獨立追蹤**　[凍結規格](TWSE_14D_PILOT_PROTOCOL_20261223.md)涵蓋 2026-12-23 至 2027-01-05。首日以獨立保存的摘要重驗為 COMPLETED。12/24、12/28、12/29 在試跑目錄未見可核驗的原始紀錄。即使剩餘四個交易日全部成功，仍須找回其中至少兩天的當日原始事件、附件與獨立摘要才能達到 7／8。另核對六個休市日、人工介入天數和維護時間。盤後行情、事後補抓及合成回放均不能替代當日證據。若無法達標，保留缺件紀錄並另訂新窗口。

## 可重跑的合成驗證

基準版本完整執行下列三組，依序為 184、6、87 項通過。結果只涵蓋列出的測試，沒有執行私人 Monte Carlo 工作流。

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=scripts:tests python -m unittest discover -s tests -p 'test_monte_carlo_*.py'
node --test tests/test_hq_v053.mjs
PYTHONPATH=scripts:tests python -m unittest test_automated_nav_v24 test_aos_terminal_read test_aos_close_research test_aos_daily_monitor test_aos_cloud_daily test_aos_cloud_task_worker test_aos_risk_alerts
```
