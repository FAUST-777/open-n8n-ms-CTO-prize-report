# HISTORY — 討論歷程與決策脈絡

## 2026-06-12

### 背景
- 原本每週人工從 PostgreSQL 抓訂單資料，存成 CSV，再手動更新 Google Sheet
- 目標：用 n8n 自動化整個流程

### 初始測試
- 原始腳本：`MS週一執行.py`，使用個人帳號連線
- 複製為 `測試bot.py`，改用獨立帳號 `n8n_auto_bot_01`（密碼走環境變數）
- 測試結果：
  - 個人帳號連線 ✅
  - n8n_auto_bot_01 帳號連線失敗 → DBA確認帳號尚未建立
  - DBA建立帳號後連線成功 ✅
  - 但缺少 SELECT 權限（FATAL: permission denied for table orders，錯誤碼 42501）
  - 待週一DBA補權限（關鍵字：「測試bot連線」）

---

## 2026-06-13

### n8n 流程設計討論

**時間區間決策：**
- 原本考慮兩種方案：cursor-based（記錄上次抓取時間）vs 現在時間反推
- 後來確認 Sheet 是全部清除重寫，不是 append 模式
- 決策：**抓全部資料（2026-01-01 至今），不限時間區間**
- 理由：每次全刪重寫，cursor-based 沒有意義，固定起始日最簡單可靠

**節點設計（最終版）：**
```
Schedule Trigger（每週一 09:00）
  → Execute a SQL query（PostgreSQL，n8n_auto_bot_01）
      └─ Error → Slack 連線失敗通知
  → IF 有資料？（檢查 order_id exists）
    ├─ true  → Clear sheet1 → Append row in sheet1
    │            → IF Sheet有更新？（讀回 Sheet 驗證）
    │              ├─ true  → Slack 成功
    │              └─ false → Slack 錯誤（未更新）
    └─ false → Slack 錯誤（無資料）
```

**關鍵決策：Clear sheet 放在 IF 後面**
- 原本 Clear 是第一步，但若 DB 失敗 Sheet 就空了
- 改為確認有資料後才 Clear，避免資料遺失

**移除 check time 節點：**
- 原本設計用 JS 計算本週時間區間（上週一～本週一 UTC）
- 後來確認不需要時間篩選，節點刪除
- SQL WHERE 改回固定起始日：`where o.created_at >= '2026-01-01 00:00:00'::timestamp`

---

## 2026-06-14

### n8n 實際設定

**Postgres 節點設定：**
- Credential：Postgres Enter（n8n_auto_bot_01）
- Operation：Execute Query
- Query Parameters：移除（不再使用 $1/$2）

**IF 節點條件：**
- `{{ $json.order_id }}` exists（String）

**遇到問題：Connection timed out**
- n8n 連線至 <DB_HOST>:5432 超時
- 原因待確認：n8n 主機 IP 可能被 DB 防火牆擋掉
- 待週一問DBA n8n 是自架還是 Cloud，確認網路連線問題

### 現有 workflow 匯出
- 檔案：`workflows/Project-Slave.json`
- 狀態：已設定好結構，DB 連線測試待確認

---

---

## 2026-06-15

### bot 連線測試完成

**n8n_auto_bot_01 帳號測試（本機 VPN 連線）：**
- DBA已補好 SELECT 權限 ✅
- 連線成功，`測試bot.py` 執行結果：
  - 訂單報表：N 筆（各狀態筆數與 DB 一致）
  - KOL 月排行：M 筆（2026-01 ～ 2026-06）
  - 驗算：每月總額一致，差額皆為 0 ✅
- 財務月結 SQL（以 payments 為主表）亦測試通過，指定區間結果正確 ✅
- **注意：本機測試需開 VPN 才能連到 <DB_HOST>:5432**

### n8n 雲端連線問題診斷

- n8n 位置確認：公司自架 n8n server（網址不公開）
- 錯誤：`NodeOperationError`，description 為 IP:port，連線超時
- 排查結果：
  - SSL 設定：`Disable` ✅（正確）
  - Port：`5432` ✅（正確）
  - **問題：credential 的 User 填的是 個人帳號，不是 `n8n_auto_bot_01`**
  - 另一風險：n8n server 的對外 IP 可能未被 DB 防火牆放行（待確認）
- 待辦：
  1. 將 n8n credential 的 User 改為 `n8n_auto_bot_01`，密碼更新
  2. 若改完仍 timeout → 請 CTO/IT 確認 n8n server 對外 IP，並在 GCP 防火牆開放 port 5432

### DEV 環境準備

- 新增 `scripts/測試bot_dev.py`：DEV 環境專用版本
- DEV 帳號：`n8n_auto_bot_01`，host：`<DB_HOST>`
- DEV 連線測試通過，DEV 資料筆數正確 ✅

### 腳本整理

- `scripts/測試bot.py`：PROD 環境（<DB_HOST>，n8n_auto_bot_01）
- `scripts/測試bot_dev.py`：DEV 環境（<DB_HOST>，n8n_auto_bot_01）

---

## 2026-06-16

### 全面上線 ✅

- n8n credential 已更新為 `n8n_auto_bot_01` 帳號
- n8n 雲端連線問題排除，PROD 與 DEV 環境皆正常運行
- n8n 自動化流程全部跑通

---

## 待解決問題

| 問題 | 狀態 | 負責 |
|------|------|------|
| n8n credential 改為 n8n_auto_bot_01 帳號 | ✅ 完成 | 本人 |
| n8n server IP 被 DB 防火牆擋 | ✅ 已解決 | CTO/IT |
| DEV 環境 host IP | ✅ 完成 | 本人 |
| n8n 整體流程運行 | ✅ 正常 | — |
