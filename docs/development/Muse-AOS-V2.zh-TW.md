# Muse 08:30 國際硬新聞晨報全則交付 V2

收到持有人通知正式環境已支援 V2 後，請更新既有每日 08:30 Asia/Taipei 任務的最後一步。保留晨報製作、存檔與發送方式，以及既有「Supabase Muse Brief」連接器和 x-muse-token 安全保管設定。勿更動 09:15 檢查。不要把憑證放入提示詞、檔案或日誌。

定稿存檔後，用既有連接器 POST 一份 UTF-8 application/json 至 https://yrccanqxzrcoknzabifz.supabase.co/functions/v1/muse-brief/publish 。禁止跟隨重新導向。沿用原有單用途憑證，不增加其他金鑰。

## 交付格式

以下是過期合成範例，勿用來覆蓋正式資料。

```json
{
  "version": "AOS_MACRO_BRIEF_V2",
  "date": "2026-12-28",
  "at": 1798417800000,
  "count": 2,
  "headline": "甲國公布利率決議",
  "limited": false,
  "items": [
    {"title":"甲國公布利率決議","summary":"央行維持政策利率，未提供下次方向。","source":"甲國央行","published_at":1798410600000},
    {"title":"乙國公布出口統計","summary":"出口年增，主要來自電子產品。","source":"乙國統計局","published_at":1798414200000}
  ]
}
```

- date 為臺北當日，at 為實際定稿時間。所有時間戳均為 13 位 Unix 毫秒整數。定稿不得晚於伺服器現在時間。
- items 按原晨報順序放入每一則公開新聞。count 必須等於陣列長度，headline 與第一則 title 完全一致。零則時 items 為空陣列，headline 為 null。來源查核受限時 limited 填 true。
- 每則只含 title（不重複，最多 180 字）、summary（自行撰寫，最多 160 字，建議 40 字內）、source（發布機構或媒體名，最多 60 字）、published_at（來源可核對的發布時間，不晚於定稿）。不得以擷取時間替代或猜測時間。三個文字欄位皆為非空單行，不含控制字元或角括號。
- 不送新聞全文、網址、指令、私人資料或投資組合。整包最多 32768 bytes。若缺少時間或其他欄位，或無法容納完整晨報，保留原稿並回報交付失敗。禁止刪除新聞湊數、拆成多次 POST 或自動退回 V1。
- HTTP 200 且 outcome 為 STORED 才算成功。失敗或未確認時照常發晨報，末尾註明狀態。保留回執 id、HTTP 狀態與 outcome。同日重送會覆蓋，沿用定稿時間，較舊版本會被拒絕。

## HQ 使用範圍

完整交付與辯論分開驗收。HQ 一場純晨報最多容納 24 則，與盤後對照最多 22 則，另受每次 8192 bytes 的輸入上限及單場預算限制。超限時停止辯論，入庫內容仍完整。只在持有人確認後才送往 Gemini。
