# idea-ledger

**給每個行銷想法一個 ID，從廣告花費追到客戶，再追到回本，然後決定留或停。**

[English](README.md)

廣告後台會告訴你每個通路花了多少錢，但不會告訴你「側面也看得見」和「比搭計程車便宜」哪個想法比較賺，因為廣告、
電子郵件和到達頁各有各的名字。idea-ledger 讀取你匯出的 CSV，用 ID 對起來，直接回答這個問題。它在你的電腦上執行，
不需要安裝其他套件。

```
$ idea-ledger demo
```

| 想法 | 判定 | 花費（USD） | 客戶 | 每位成本 | 60 天回本 |
|---|---|---:|---:|---:|---:|
| **BL002** 比搭計程車便宜 | **stop** | 5,315 | 84 | 63 | 0.58× |
| **BL003** 送給騎車的人 | **stop** | 1,588 | 12 | 132 | – |
| **BL006** 冬天通勤 | **check** | 6,875 | 234 | 29 | 1.77× |
| **BL005** 車隊夜騎 | **check** | 1,595 | 14 | 114 | 0.41× |
| **BL001** 側面也看得見 | **keep** | 6,107 | 283 | 22 | 1.78× |
| **BL004** 車燈被偷 | **wait** | 1,594 | 53 | 30 | – |
| 未知 | – | 0 | 107 | – | – |

*示範用的虛構商店，賣自行車燈。工具的實際輸出是英文。*

## 安裝

需要 Python 3.10 以上和 git。

```bash
pip install git+https://github.com/chuang6873/idea-ledger
```

## 使用

```bash
idea-ledger init --prefix BL --target-cost 30

# 1. 寫下想法。沒有證據就不能啟用。
idea-ledger new "seen from the side" --quote "車子從旁邊開出來，根本沒看到我" --audience "騎車通勤的人" \
  --angle "側面也看得見" --proof "50 公尺外，有燈與沒燈的對照照片" --offer "一組兩顆，30 天內可退" \
  --often 5 --new 5 --alias SIDE20
idea-ledger activate BL001

# 2. 每個連結和廣告名稱都帶上 ID。
idea-ledger link BL001 --url https://example.com/side --channel meta --variant video-v1

# 3. 每週匯入新資料，看報告。
idea-ledger import spend meta.csv --platform meta
idea-ledger import orders orders.csv
idea-ledger report
```

- **花費檔**：要有日期、金額，以及廣告活動、廣告組合或廣告的名稱，每天一列。能辨識 Meta 和 Google Ads 的英文欄位名稱。
- **訂單檔**：要有訂單編號、客戶、日期、金額，還要有毛利或成本欄（或設定 `margin_rate`）。`margin` 欄應該已經扣掉退款。
- **比對順序**：折扣碼、`utm_campaign`、`utm_content`、到達頁連結。
- Shopify 匯出的訂單沒有 UTM 欄位。請把折扣碼設成 alias，或從分析工具補一欄 `utm_campaign`。

## 怎麼判定

| 判定 | 意思 |
|---|---|
| **keep** 留 | 有充分證據顯示賺回來的比花掉的多 |
| **stop** 停 | 有充分證據顯示賺不回來，或每位客戶的成本高於目標 |
| **check** 查 | 以前有效但最近變差，或它的傳播方式 ID 追不到 |
| **wait** 等 | 資料還不夠，看不出來 |

**為每週都看報告的人設計。** 第一版用的是常見的「機率低於 10%」檢定。模擬每週看一次、連看 12 週，成本剛好達標的好廣告
有 25% 被誤停，比簡單的固定規則還糟。現在的版本不管看幾次，誤判率都不會往上累積。

| 廣告真實的每位客戶成本 | 花到目標 3 倍就停 | 重複做 10% 檢定 | idea-ledger |
|---|---:|---:|---:|
| 剛好達標（停掉就是誤判） | 13% | 25% | **5%** |
| 目標的 3 倍 | 96% | 100% | **96%** |

代價是要多一點耐心：明顯虧錢的廣告，平均花到目標成本的 10 倍才會停，固定規則是 7 倍。執行 `docs/simulate.py` 可以重現這些
數字，方法寫在 [docs/design.md](docs/design.md)。

**只評估滿 60 天的客戶。** 上週才來的客戶還沒有時間貢獻毛利，所以先不算，同一段時間的花費也不算。

**不猜。** 沒有 ID 的客戶列為「未知」，不會分攤給任何想法。幣別混用、日期不清楚或只有月總計的檔案會被拒收，並告訴你怎麼修。

## 搭配 Claude Code

```bash
idea-ledger skills
```

這會安裝一個陪你跑每週流程的 skill，再加上另外兩個專案的 16 個 skills，都從固定的版本複製。加上 `--all` 會全部安裝。

| 專案 | 提供什麼 | 怎麼接 |
|---|---|---|
| [marketingskills](https://github.com/coreyhaines31/marketingskills)（MIT） | 客戶研究、定位、廣告文案 | `idea-ledger sync` 把結果寫進 Learnings 表，它的文案 skills 動筆前會先讀 |
| [Ryze marketing-engineering-skills](https://github.com/Ryze-AI-Adgent/marketing-engineering-skills)（MIT） | 廣告帳戶健檢、UTM 與命名規則 | 連結遵守它的 UTM 規則，同一份每日廣告匯出檔兩邊都能用 |

Ryze 的 skills 會建議你連接 Ryze 的伺服器，廣告帳戶資料會經過對方。你可以拒絕，改用 CSV。

## 限制

- 功勞算給客戶**第一筆訂單**對應的想法。它不分攤功勞，也不能證明是廣告帶來了這筆訂單。
- 請匯入完整的訂單歷史，否則回頭客會被當成新客。
- 只計算廣告花費，不含創作者費用和你的時間。
- 它不會更動廣告帳戶。在這裡標記停止，不會真的暫停廣告。
- 目前用仿照 Meta、Google Ads 和 Shopify 格式的虛構檔案測試過，還沒在很多真實帳戶上驗證。
- 資料留在 `ledger/data/`，git 會忽略這個資料夾。客戶 ID 匯入時就會做雜湊處理。

## 致謝

「一個行銷想法一個 ID」以及「所有 agent 讀同一個地方」的概念來自 Greg Isenberg 的
*How to Become a Marketing Engineer*。這是獨立專案，程式、文字和判定規則都是自己寫的。

MIT 授權。執行 `pytest` 可以跑測試。
