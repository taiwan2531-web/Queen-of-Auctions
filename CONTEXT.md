# 領域模型 CONTEXT.md — 法拍物件網頁發布工具

本檔記錄專案的共同詞彙（ubiquitous language）。命名物件、模組、函式時，優先沿用這裡的詞。

## 詞彙

### 物件（Property / Item）
一筆法拍標的。權威資料源是 `104woo.html` 內的 `BASE_ITEMS`（陣列，每筆含案號、地址、開標日、底價、機能等），代號為 `wNNN`（如 `w357`）。每筆物件對應一個 `wNNN/index.html` 物件頁。

### 物件生命週期（Object lifecycle）
物件從「上架 → 開標 → 下架 → 刪除」的狀態流轉：

| 轉換 | 觸發條件 | 由誰執行 |
|------|----------|----------|
| 上架 | 批次產線生成物件頁並寫入 BASE_ITEMS | `publish_new.py` |
| 下架 | 開標時刻 ＋ 3 小時（見「下架判定」） | `delist.js`（瀏覽器端即時判定） |
| 停拍下架 | 官方公告停拍、拍定，或查不到公告（見「停拍名單」） | 人查過公告後，寫進 `delist.js` 的 `STOPPED` |
| 刪除 | 下架後再滿 7 天 | `purge_expired.py`（需人為執行） |

「下架」是**顯示層的即時判定**（不改資料）；「刪除」是**實際移除資料**（資料夾＋BASE_ITEMS），
並會重建相鄰物件的導覽鏈。兩者共用同一套開標時刻演算法，保留期可用 `--days` 調整。

### 下架判定（Delisting predicate）
判斷一筆物件是否已到期下架的規則，是本專案的**單一真理源**，實作於 `104woo-assets/delist.js`。

- **規則**：開標時刻 + `DELIST_HOURS`（＝3）小時後即下架。
- **沒有開標時間的**：`00:00` 是公告應買，日期是應買期限；空值或無法解析是時間未知。兩種都以當日 **17:00** 起算，所以應買物件在期限當天 20:00 後下架。
- **時區**：固定台灣 `+08:00`。
- **對外 interface**：
  - `Delist.isExpired(dateISO, time, nowMs?)` — 純函式，回傳布林。
  - `Delist.isOff(code, dateISO, time, nowMs?)` — 已過期，或在停拍名單裡。總覽和上／下物件用它過濾。
  - `Delist.applyToPage()` — 物件頁載入時讀 `<body data-auction / data-auction-time>`，過期則套 `expired` class、改標題。
- **消費者**：`104woo.html`（總覽列表與詳細頁）＋每一張 `wNNN/index.html`（載入 `../104woo-assets/delist.js`）。
- **測試**：`delist.test.html`（雙擊即跑，釘住規則與 `00:00` 邊界）。

> 這個 seam 收斂前，同一規則曾散落於 `104woo.html`、`template.html`、410 張物件頁與生成器，出現「3 小時／3 天／1 天」三種互相矛盾的版本。deletion test：刪掉 `delist.js`，下架複雜度會重現在所有消費者——證明它 earning its keep。

### 停拍名單（STOPPED）
開標日還沒到，但官方公告已停拍、已拍定，或查不到公告的物件。名單是 `104woo-assets/delist.js` 裡的 `STOPPED`，格式是 `代號: [網站上的開標日, 原因]`，原因只能是 `停拍`、`拍定`、`待確認`。

- **要有人看過公告才加**，不要由程式自動加。104 上找不到的物件不一定是停拍，排程只在 Telegram 通知裡列出代號。
- **重新排定拍賣後會自動恢復刊登**：開標日變了，就對不上名單裡的日期。
- 名單上的物件不會出現在總覽、網站地圖和貼文草稿；物件頁只留名稱、說明和聯絡資訊（經紀業名稱必須留著）。
- 改完要跑 `python build_seo.py`，搜尋摘要和分享文字才會跟著換。

### 和公告相符的寫法（item_facts.py）
104 法拍網的資料有幾種不能照抄，改正的規則全部在 `item_facts.py`。`fix_city_labels.py` 跑完會接著跑它，改寫 `BASE_ITEMS` 和還沒到期的物件頁。

**來源欄位不改**（`auc`、`time`、`bld`……）：`publish_new.py` 要拿它們和來源比對，改了會被當成有新的拍賣。改正後的值放在另外的欄位：

| 欄位 | 意思 |
|------|------|
| `reg`、`unreg` | 登記坪數、未保存登記坪數。沒有 `reg` 代表看不出有沒有登記，畫面只寫「建物面積」 |
| `addOn` | 連同沒登記的部分一起拍，但沒寫面積。值是頁面上的說法：「增建」或「未保存登記的部分」 |
| `aucText` | 「公告應買」，或公告上的拍次。畫面一律用它 |
| `when` | 印在照片上的拍次和日期。有這個欄位時，`burn_price.ps1` 用它取代 `auc` 和開標日 |
| `openTime`、`court` | 金拍的開標時間（`time` 是開始投標的時間）和投標地點 |

`publish_new.py` 另外會寫兩個欄位：`age` 是來源的屋齡，`0000000` 代表沒有資料，多半是沒登記的建物；`geoBad` 是核對過、和地址不符的座標，下次遇到同一個就不再用。

頁內詳細頁（`104woo.html` 的 `detailView`）有一份相同的文字，改 `item_facts.py` 的用詞時要一起改。

### 生成器（Generator）
把物件資料變成物件頁的東西。目前是 `publish_new.py`（位於「法拍 104」專案）批次產線，一次生成多筆 `wNNN` 物件頁。

生成器**不內嵌下架規則**，只輸出 `<body data-auction>` data 屬性 + `<script src="../104woo-assets/delist.js">`。

> **舊系統（已於 2026-07-24 退役）**：`publisher.html`（瀏覽器手動發布）＋ `template.html`（模板）＋ `index.html`（舊總覽）＋ hash 代號物件（如 `3kagzo/`）。工具檔已刪除，僅保留 hash 代號物件頁作封存（各自內嵌舊下架 script，不依賴 `delist.js`）。

### 語音克隆（Voice clone）
物件頁的 `voice.mp3`，由「法拍女王 陳慧瑜」參考音色（`voices/法拍女王 陳慧瑜/`）克隆。雲端 `sync_voices.py`（GitHub Actions，缺 `voice.mp3` 才生成）或本地流程產生。參考音色是唯一真理源，換音色只需替換該資料夾內的 `ref_voice.wav` + `prompt.txt`。
