# n8n-ms-CTO-prize-report

## 專案目的
自動化每週 MS（MS_system）訂單資料抓取，每週一 09:00 自動執行，將 PostgreSQL 資料寫入 Google Sheets。

此專案為 CTO Prize 競賽提案使用，展示「原有人工流程 → AI 工具與自動化工作流程」的改善成果。

---

## 架構說明

```
Schedule Trigger（每週一 09:00）
  → Execute a SQL query（PostgreSQL）
      └─ Error → Slack 錯誤通知（DB 連線失敗）
  → IF 有資料？
    ├─ true  → Clear sheet → Append row → IF Sheet有更新？
    │                          ├─ true  → Slack 成功通知
    │                          └─ false → Slack 錯誤通知（未更新）
    └─ false → Slack 錯誤通知（無資料）
```

---

## n8n 節點說明

| 節點 | 類型 | 說明 |
|------|------|------|
| Schedule Trigger | Trigger | 每週一 09:00 自動觸發 |
| Execute a SQL query | PostgreSQL | 連線 MS DB，抓取 2026-01-01 至今所有訂單資料 |
| IF 有資料？ | IF | 檢查 `order_id` 是否存在，確認 DB 有回傳資料 |
| Clear sheet1 | Google Sheets | 清空 Sheet 舊資料 |
| Append row in sheet1 | Google Sheets | 將 DB 資料寫入 Sheet |
| IF - Sheet有更新？ | IF | 讀回 Sheet 確認寫入成功 |
| Read sheet after append | Google Sheets | 讀取 Sheet 驗證資料 |
| Slack 成功通知 | Slack | 通知「MS每週訂單已更新」 |
| Slack 錯誤通知（無資料） | Slack | 通知「檢查到沒有資料」 |
| Slack 錯誤通知（未更新） | Slack | 通知「沒有更新資料」 |
| Slack 錯誤通知（DB連線失敗） | Slack | 通知 DB 連線錯誤訊息 |

---

## SQL 抓取欄位

| 欄位 | 說明 |
|------|------|
| order_id | 訂單編號（slug） |
| 訂單狀態 | canceled / 其他狀態 |
| 待確認時間 | 訂單建立時間（台灣時間） |
| 待付款時間 | 確認時間（台灣時間） |
| 付款時間 | 付款時間（台灣時間） |
| 已出貨時間 | 完成時間（台灣時間） |
| KOL名稱 | 零售商店名稱 |
| 訂單金額 | suppliable_quantity × campaign_price |
| 供應商名稱 | 供應商店名稱 |
| 活動ID | campaign slug |
| 活動名稱 | campaign title |
| 檢查流程 | 自動檢查各狀態時間是否完整 |

---

## DB 連線設定

- Host: `<DB_HOST>`
- Port: `5432`
- Database: `MS_system`
- User: `n8n_auto_bot_01`
- Password: 存放於 n8n Credentials，請勿寫入此文件

---

## Google Sheet

- 目標 Sheet：`N8N_Demo`（Sheet1）
- 模式：每次全部清除後重新寫入

---

## 待辦事項

- [ ] 確認 n8n_auto_bot_01 帳號對所有資料表的 SELECT 權限（DBA處理中）
- [ ] 確認 n8n 主機 IP 是否能連線到 DB（<DB_HOST>:5432，目前 Connection timed out）
- [ ] 手動執行一次完整流程測試
- [ ] 將 Schedule Trigger 接回主流程（目前 Manual Trigger 已接好）
- [ ] 正式上線後確認每週一 09:00 自動執行正常

---

## 檔案結構

```
workflows/
  Project-Slave.json    # n8n workflow 匯出檔（可直接匯入 n8n）
README.md
HISTORY.md
```
