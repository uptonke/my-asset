# R-1 離線研究辯論

基線 `f04a1bee46d5fa7307fe1420eb352c891412e3d3`。自由問題由提問者配一個可判斷正反的命題，讓不同輪次的「同意」指向同一件事。範例全為合成資料。

```sh
python -m aos.debate < tests/fixtures/aos_debate_v1.json
python -m unittest discover -s tests -p test_aos_debate.py
```

將範例的 turns 清空即可開始新題。保留 question、proposition、evidence，逐次依 next 指定的 role 和 reply_to 加入發言，重跑同一命令。每則發言提供 text、立場 FOR、AGAINST 或 OPEN，以及 refs 證據編號清單。無引用只能保留意見。問題與發言均視為文字，不能指定工具或執行動作。

Python 端可用 `run_panel(topic, responders, rounds=3)`。topic 是上述前三欄，responders 是由可信呼叫端提供的三個純離線函式，依 CIO、CRO、AUDITOR 鍵取用。每次只收到截至此刻的完整狀態，回傳一則發言。不得注入外部服務。引擎不計量呼叫端自訂函式內部的行為。CRO 回應本輪 CIO，稽核回應雙方，次輪 CIO 回應前輪 CRO 及稽核。上限三輪九則，任一發言不符契約即停止。

每輪結束由規則整理最新立場、保留意見與改變立場的發言序號。範例第一輪意見分歧，第二輪第 4、6 則修正立場，共同反對「資料足以歸因」。sha256 依既有 digest 計算輸出除自身外的內容，可供同輸入重播比對。共識只記錄立場一致，引用檢查只核對編號存在，未核實內容或因果關係。

本段不接正式協調器、HQ、模型、持倉、資料庫或排程。既有財務重算與 AOS_MEETING_V1 保持原契約。Validation Gate 使用合成資料；回退可還原本提交。
