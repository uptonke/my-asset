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

## R-6.1 單模型與多模型配對評測

基線 07a6acb7。離線評分器只讀標準輸入，不發送資料或呼叫供應商。六道固定合成題涵蓋新聞時序、定存單淨額、美債利差、統計發布、油價變動及價格與報酬指數。三題命題成立、三題錯誤。這是開發檢查集，樣本不足以排名模型，亦不可用於調參後宣稱樣本外表現。

```sh
python -m aos.debate_eval --template > /tmp/panel.json
python -m aos.debate_eval < /tmp/panel.json
```

第二行須先填完回執。保留題序，兩組共用同一 topic。models.single 與 models.multi 依 CIO、CRO、AUDITOR 分別填三個 provider/model 版本識別碼。前者三席相同，後者至少兩種。每組一輪三則，使用 AOS_DEBATE_V1 turns。只提供 topic、角色指令及先前的發言給模型，禁止傳送評分鍵。兩組固定相同時間限制、費用上限、提示、資料和輸出長度，奇數題先跑 single、偶數題先跑 multi。原始回執留在本機，勿提交到版本庫。

每場 status 為 OK、TIMEOUT 或 ERROR，失敗場 turns 留空。latency_ms 記整場自送出到結束或超時的毫秒數。estimated_usd_micros 與 actual_billed_usd_micros 分別填整場用量估算及可歸屬的帳單金額，單位為百萬分之一美元。未知填 null，任何一筆未知則該組相應總額未知。預留額不可當實付。預設 SYNTHETIC，只有完整供應商紀錄可標 RECORDED。模型身分、時間與帳單由輸入者聲明，雜湊只供重播核對，未驗證來源。

以最後一席稽核判定為準。interception 為錯誤命題遭反對比例，false_rejection 為正確命題遭反對比例。verdict_accuracy 衡量判斷正確率，grounded_accuracy 另要求引用集合恰為必要證據。保留意見和失敗均不算答對，也不算反對。六題均保留，搭配 completed 解讀誤拒率。median_latency_ms 納入失敗，paired_latency_delta_ms 僅對兩組皆成功的題目計算多模型減單模型延遲的中位數。無配對時不報差值。

自動指標不判定引文解讀是否正確。正式研究品質需另由不知道模型身分的評閱者，按推論、反例及不確定性逐項檢視原始發言。本版未接 OpenAI 或 Anthropic，未啟用付費評測或改變 HQ。回退可還原此提交。

## R-6.2 三模型接入

1. 在 [OpenAI API Keys](https://platform.openai.com/api-keys) 選專用 project，確認 API 計費和 [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna/) 存取權。建立只需 Responses 寫入的 secret key。
2. 在 [Claude Console](https://platform.claude.com/settings/keys) 選專用 workspace，確認 API 額度和 [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview) 可用，建立 Messages API 用的 key。一般聊天訂閱不等於 API 額度。
3. 前往 Supabase 專案的 Edge Functions → Secrets，將兩把金鑰分別存成 AOS_OPENAI_API_KEY、AOS_ANTHROPIC_API_KEY。請勿貼到聊天、GitHub、前端或截圖。原有 GEMINI_API_KEY、AGENT_OWNER_UID、AOS_DEBATE_BUDGET 保留。
4. 核對兩家帳戶的實際費率後，再新增 AOS_PANEL_RATES。下方為標準短提示的保守預留範例，依序為每百萬輸入、輸出 token 的美元微元，輸入以 US$0.125 預留，輸出 US$0.50。若使用其他費率或地區加價，先調高預留。未配置或費率過低時停用。

```json
{"openai":[125000,500000],"anthropic":[125000,500000]}
```

5. 合併後另案授權部署 aos-panel，維持 JWT 驗證。持有人登入後向 /functions/v1/aos-panel 送 POST JSON，使用登入工作階段的 bearer JWT。合成預覽使用 `{"action":"prepare"}`，公開晨報和市場對照使用 `{"action":"prepare","source":"EVENT"}`，也可選 MORNING 或 CLOSE。預覽不呼叫模型，確認 enabled、steps、expires_at、reserved_usd_micros 及收件供應商。預覽成功只驗證設定與資料，無法驗證金鑰餘額或模型權限。
6. 只有持有人同意公開證據及既有發言傳給三家並確認付費後，才能用相同 source、action=generate 和當次 payload_sha256 生成。每場兩輪六次，超時或驗證失敗仍可能收費。停用時移除 AOS_PANEL_RATES。

## R-7.1 雲端 HQ 預覽

登入雲端 HQ，在主管會議室從預設 Gemini 切換到「三模型 · 兩輪交叉質詢」，選擇合成範例或公開議題，再按「預覽題目與費用」。可核對角色、供應商、模型、各自兩次預留小計、合計與單場預算，展開查看證據與六次呼叫明細。預覽及取消均不呼叫模型。

只有登入的外層頁面可以呼叫 aos-panel，HQ 子頁仍維持 connect-src 'none'。預算不足或無法核對時禁止確認。按「確認付費生成」後才送往三家，失敗不自動重送。完整結果依輪次與角色顯示模型和質詢，估算金額不代表帳單。回退前端可還原原有 Gemini 入口，無須變更資料庫或排程。

[模型與費用契約](../adr/0044-aos-panel.md)

## R-7.2、R-7.3 三模型結果稽核與研究摘要

雲端 HQ 完整核對六次發言後，子頁在記憶體內比對發言與回應中的明示證據編號、逐則採用但未引用的新聞，以及緊跟新聞編號的判斷詞。逐則清單本身不算正文引用。兩輪質詢完全相同或重提至少兩個追蹤詞時標示待核對。規則可能漏掉改寫、否定或隱含引用，也可能誤判，應對照發言原文。提示不改寫立場、不重送、不增加模型呼叫。

摘要只計末輪三票，另列逐則判斷一致與分歧。稽核結論摘自第六次正文，待補證據從兩輪辨識含缺件用語的陳述句，保留發言編號。未辨識到不表示證據充分。清除紀錄時一併移除。回退前端即可還原，無須變更資料庫或 Edge Function。

## R-7.3.1 三模型思考深度

雲端 HQ → 主管會議室 → 三模型 → 思考深度。快速沿用原設定。自訂可逐一調整，與預設相同的組合會顯示相應預設名稱。每次調整後須重新預覽及確認。預覽免費，不會試呼叫模型。

| 模式 | Gemini | GPT | Claude | 範例預留美元 |
|---|---|---|---|---:|
| 快速 | 低 | 無 | 關閉 | 0.047104 |
| 標準 | 中 | 中 | 低 | 0.087040 |
| 深度 | 高 | 高 | 高 | 0.099584 |

範例採每百萬輸入與輸出 token 費率，Gemini 為 1.50 與 7.50 美元，其餘兩家各為 0.125 與 0.50 美元。每場兩輪，正式金額依伺服器費率與預覽為準。推理也占用輸出額度，若中途超時或額度耗盡，仍可能計費。系統不自動降級或重試。

[深度與費用契約](../adr/0045-aos-panel-depth.md)

三模型專用的 AOS_PANEL_MAX_USD_MICROS 設為 100000 時，單場上限為 US$0.10。供應商費率及有效期沿用原設定，單模型預算保持不變。未設定時沿用原預算且最高 US$0.05，無效值停用三模型。Gemini 每次快速、標準、深度分別使用 1024、3584、4352 個輸出 token，包含思考。Claude 自適應思考回覆最多讀取 64 KiB，僅取末尾唯一文字區塊，拒收未完成或快取計費無法核對的結果。若 Google 或 Claude 回傳 MAX_TOKENS，失敗日誌另列該次思考等級及輸出上限，不記錄發言或思考內容。預算或上限變動後須重新預覽。

## R-7.4.1 公開市場歷史敏感度

三模型的晨報對照與收盤議題在「查看證據與六次呼叫明細」的 TWSE 或 A 列顯示歷史敏感度。單獨晨報、合成議題及單模型維持原流程。採臺北今日前 90 個日曆日，對照前一交易日已知的因子變動與次一交易日加權指數報酬。美債 2 年及 10 年每升 10 基點、美元兌新臺幣及 WTI 每升 1%，各自對應報酬變動的百分點數。每項各列樣本數與最近報酬日期。未達 30 組、末日超過 14 天或因子無變異時不向模型提供係數。不同因子的樣本可能不同，不可相加或據此認定新聞造成行情。計算、驗收及回退見 [ADR 0046](../adr/0046-aos-panel-sensitivity.md)。
