# 台鐵列車時刻表爬蟲與查詢系統（ch24）

本專案示範如何透過 Python 爬取台灣鐵路（台鐵）官網的熱門車站代碼與列車時刻表，並從教學 Notebook 一步步封裝為指令列腳本與 Tkinter 桌面圖形介面應用程式。

## 專案結構

```text
ch24/
├── ch24.ipynb               # 台鐵時刻表爬蟲教學與實作步驟（Jupyter Notebook）
├── train.py                 # 基礎爬蟲函式封裝腳本（常用站點查詢、時刻表查詢）
├── tra_schedule_app-v2.py   # Tkinter 台鐵列車時刻智慧查詢系統（GUI 桌面版）
└── README.md                # 專案說明文件
```

## 檔案說明

### 1. `tra_schedule_app-v2.py`（推薦使用）
以純函式架構（未使用 Class）實作的 Tkinter 桌面應用程式，提供完整的台鐵班次查詢體驗：
- **動態驗證與站點載入**：使用 `requests.Session` 連線台鐵首頁，自動擷取最新 `_csrf` Token 與 `#cityHot` 常用車站清單（連線逾時時自動切換至 12 個常用站點的離線備援）。
- **直覺操作介面**：支援出發／抵達站下拉選單、起訖站一鍵互換、乘車日期（`YYYY/MM/DD`）、時段區間與車種篩選。
- **非同步背景查詢**：透過 `threading.Thread` 搭配 `root.after` 更新畫面，查詢期間視窗不卡頓。
- **班次表格與重點標示**：使用 `ttk.Treeview` 呈現車種／車次、出發時間、抵達時間、行駛時間、全票票價與備註，並對普悠瑪、太魯閣、EMU3000 列車加上暖橘底色強調。
- **一鍵匯出 CSV**：支援將目前查詢結果匯出為 `UTF-8 with BOM (utf-8-sig)` 編碼的 CSV 檔，方便以 Excel 直接開啟而不亂碼。

### 2. `train.py`
將爬蟲流程精簡為兩個函式，適合做為模組或學習範例：
- `get_stations()`：抓取台鐵首頁常用車站名稱與代碼對照字典。
- `get_train_data(startStation, endStation, rideDate, startTime, endTime)`：發送 POST 請求查詢時刻表並回傳二維串列。

### 3. `ch24.ipynb`
包含 30 個 Cell 的互動式筆記本，完整記錄從送出表單請求、使用 `BeautifulSoup` 解析 `table.itinerary-controls` 與 `tr.trip-column`、轉換為 `pandas.DataFrame`，到取得常用車站代碼的開發過程。

## 環境需求與安裝

- **Python 3.8+**（需內建 `tkinter`，Windows 官方安裝包預設已包含）

安裝第三方相依套件：

```bash
# 執行 GUI 程式（tra_schedule_app-v2.py）所需套件
pip install requests beautifulsoup4

# 若要執行 ch24.ipynb 或 train.py，另需安裝
pip install lxml pandas jupyter
```

> **注意**：`ch24.ipynb` 與 `train.py` 皆有引用自訂工具模組 `from tools import get_soup`，執行這兩個檔案前請確認 Python 模組搜尋路徑中存在對應的 `tools.py`。`tra_schedule_app-v2.py` 則為獨立檔案，不依賴 `tools`。

## 使用方式

### 啟動 GUI 桌面應用程式

```bash
python tra_schedule_app-v2.py
```

1. 程式啟動後會於背景自動載入台鐵常用車站清單。
2. 選擇 **出發站**、**抵達站**（可點擊 `⇄ 互換` 快速對調）、輸入 **乘車日期** 與 **起訖時間**。
3. 點擊 **🔍 立即查詢班次** 檢視結果。
4. 如需保存班次表，點擊 **📥 匯出 CSV** 選擇存檔位置即可。

### 執行基礎爬蟲腳本

```bash
python train.py
```

### 開啟教學 Notebook

```bash
jupyter notebook ch24.ipynb
```

## 技術原理與資料來源

- **首頁（站點與 CSRF Token）**：`https://www.trc.com.tw/tra-tip-web/tip`
- **時刻表查詢端點（POST）**：`https://www.trc.com.tw/tra-tip-web/tip/tip001/tip112/querybytime`
- **HTML 解析目標**：
  - 常用站點：`#cityHot` 內各 `<li>` 與 `<button title="...">`
  - 班次清單：`table.itinerary-controls` 下的 `tr.trip-column`

## 注意事項與已知問題

1. **靜態 `_csrf` 限制**：`ch24.ipynb` 與 `train.py` 中的 `_csrf` Token 為固定字串，若過期可能導致查詢失敗；正式使用建議參考 `tra_schedule_app-v2.py` 透過 `Session` 動態取得。
2. **車種篩選鍵值不一致（`tra_schedule_app-v2.py`）**：目前下拉選單選項為 `"對號列車 (自強/莒光/普悠瑪/太魯閣)"`，但程式內 `type_map` 對應的鍵為 `"對號列車 (自強/莒光)"`，選取該項目時會回退為顯示全部車種。
3. **官網變動風險**：本專案直接解析台鐵官網 HTML 結構與表單欄位，若台鐵網站改版或網域調整，爬蟲邏輯需隨之更新。
