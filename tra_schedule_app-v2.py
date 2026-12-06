import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import requests
from bs4 import BeautifulSoup
import csv
from datetime import datetime
import threading

# ==========================================
# 全域 Session 與快取設定（純函式架構，不使用 Class）
# ==========================================
session = requests.Session()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
station_dict = {}
current_results = []


# ==========================================
# 爬蟲與資料處理函式
# ==========================================
def fetch_stations_and_csrf():
    """連線台鐵首頁，動態取得最新 _csrf Token 與熱門車站代碼對照表"""
    url = "https://www.trc.com.tw/tra-tip-web/tip"
    try:
        resp = session.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # 動態擷取 _csrf
        csrf_input = soup.find("input", {"name": "_csrf"})
        csrf_token = csrf_input.get("value") if csrf_input else ""

        # 擷取熱門車站
        city_hot = soup.find(id="cityHot")
        stations = {}
        if city_hot:
            for li in city_hot.find_all("li"):
                btn = li.find("button")
                if btn and btn.get("title"):
                    stations[li.text.strip()] = btn.get("title")

        return stations, csrf_token
    except Exception as e:
        print(f"取得站點與 Token 失敗: {e}")
        return {}, ""


def query_train_schedule(
    start_code, end_code, ride_date, start_time, end_time, filter_mode
):
    """發送 POST 請求查詢台鐵時刻表，並依據車種條件過濾回傳二維串列"""
    # 每次查詢前先刷新一次頁面確保 _csrf 與 Session Cookie 有效
    _, csrf_token = fetch_stations_and_csrf()
    if not csrf_token:
        raise RuntimeError("無法取得台鐵網站安全驗證碼 (_csrf)，請檢查網路連線。")

    api_url = "https://www.trc.com.tw/tra-tip-web/tip/tip001/tip112/querybytime"
    # 統一以 ALL 向台鐵查詢，避免台鐵官網 radio button 欄位名稱與代碼版本變動導致查無資料
    payload = {
        "_csrf": csrf_token,
        "startStation": start_code,
        "endStation": end_code,
        "transfer": "ONE",
        "rideDate": ride_date,
        "startOrEndTime": "true",
        "startTime": start_time,
        "endTime": end_time,
        "trainTypeList": "ALL",
        "queryClassification": "NORMAL",
    }

    resp = session.post(api_url, data=payload, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    table = soup.find("table", class_="itinerary-controls")
    if not table:
        return []

    trs = table.find_all("tr", class_="trip-column")
    datas = []
    non_reserved_keywords = ("區間", "普快")

    for tr in trs:
        cols = [td.text.strip() for td in tr.find_all("td")]
        if len(cols) >= 5:
            # 清理車種與車次字串（移除多餘換行與空白）
            train_info = " ".join(cols[0].split())

            # 本地端精準車種過濾
            is_non_reserved = any(k in train_info for k in non_reserved_keywords)
            if filter_mode == "RESERVED" and is_non_reserved:
                continue
            if filter_mode == "NON_RESERVED" and not is_non_reserved:
                continue

            dep_time = cols[1]
            arr_time = cols[2]
            duration = cols[3]
            price = cols[-4] if len(cols) >= 6 else "-"
            note = " ".join(cols[-1].split()) if cols[-1] else ""
            datas.append([train_info, dep_time, arr_time, duration, price, note])

    return datas


# ==========================================
# GUI 事件處理函式
# ==========================================
def on_swap_stations():
    """起訖站一鍵互換"""
    s = start_var.get()
    e = end_var.get()
    start_var.set(e)
    end_var.set(s)


def on_export_csv():
    """將目前查詢結果匯出成 CSV 檔案"""
    if not current_results:
        messagebox.showwarning("無資料", "目前沒有可匯出的查詢結果！")
        return

    file_path = filedialog.asksaveasfilename(
        defaultextension=".csv",
        filetypes=[("CSV 檔案", "*.csv")],
        initialfile=f"台鐵時刻表_{start_var.get()}到{end_var.get()}_{date_var.get().replace('/', '')}.csv",
        title="儲存查詢結果",
    )
    if not file_path:
        return

    try:
        with open(file_path, mode="w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(
                ["車種 / 車次", "出發時間", "抵達時間", "行駛時間", "全票票價", "備註"]
            )
            writer.writerows(current_results)
        messagebox.showinfo(
            "匯出成功",
            f"已成功匯出 {len(current_results)} 筆班次資料！\n儲存路徑：{file_path}",
        )
    except Exception as e:
        messagebox.showerror("匯出失敗", f"寫入檔案時發生錯誤：{e}")


def update_tree_results(rows, err_msg=None):
    """在主執行緒更新 Treeview 表格與狀態列"""
    global current_results
    search_btn.config(state="normal", text="🔍 立即查詢班次")

    if err_msg:
        status_var.set(f"❌ 查詢發生錯誤：{err_msg}")
        messagebox.showerror("查詢失敗", err_msg)
        return

    # 清空舊資料
    for item in tree.get_children():
        tree.delete(item)

    current_results = rows
    if not rows:
        status_var.set("⚠️ 查無符合條件的列車班次，請調整時間、日期或車種篩選再試。")
        return

    for idx, row in enumerate(rows):
        tag = "evenrow" if idx % 2 == 0 else "oddrow"
        # 若為太魯閣/普悠瑪/新自強，加上亮點標記
        if any(k in row[0] for k in ["普悠瑪", "太魯閣", "3000"]):
            tag = "expressrow"
        tree.insert("", "end", values=row, tags=(tag,))

    status_var.set(
        f"✅ 查詢完成！共找到 {len(rows)} 班列車（{start_var.get()} ➔ {end_var.get()}｜{train_type_var.get()}）"
    )


def on_search_click():
    """驗證輸入並啟動背景執行緒查詢（避免視窗卡頓）"""
    s_name = start_var.get().strip()
    e_name = end_var.get().strip()
    ride_date = date_var.get().strip()
    s_time = start_time_var.get().strip()
    e_time = end_time_var.get().strip()

    if s_name not in station_dict or e_name not in station_dict:
        messagebox.showwarning("站點錯誤", "請從下拉選單選擇有效的起點與終點車站！")
        return
    if s_name == e_name:
        messagebox.showwarning("站點重複", "起點站與終點站不能相同！")
        return

    type_map = {
        "全部車種 (ALL)": "ALL",
        "對號列車 (自強/莒光/普悠瑪/太魯閣)": "RESERVED",
        "非對號列車 (區間/區間快)": "NON_RESERVED",
    }
    filter_mode = type_map.get(train_type_var.get(), "ALL")

    search_btn.config(state="disabled", text="⏳ 查詢連線中...")
    status_var.set(f"🔄 正在向台鐵查詢 {ride_date} {s_name} ➔ {e_name} 的列車時刻...")

    def worker():
        try:
            rows = query_train_schedule(
                station_dict[s_name],
                station_dict[e_name],
                ride_date,
                s_time,
                e_time,
                filter_mode,
            )
            root.after(0, lambda: update_tree_results(rows, None))
        except Exception as exc:
            root.after(0, lambda: update_tree_results([], str(exc)))

    threading.Thread(target=worker, daemon=True).start()


def init_stations_async():
    """啟動時於背景載入台鐵熱門站點"""
    status_var.set("🔄 正在連線台鐵網站載入常用車站列表...")

    def worker():
        stations, _ = fetch_stations_and_csrf()

        def apply_stations():
            global station_dict
            if stations:
                station_dict = stations
                names = list(stations.keys())
                start_cb["values"] = names
                end_cb["values"] = names
                if "桃園" in names:
                    start_var.set("桃園")
                else:
                    start_var.set(names[0])
                if "彰化" in names:
                    end_var.set("彰化")
                else:
                    end_var.set(names[-1])
                status_var.set(
                    f"✅ 已載入 {len(names)} 個常用車站，請選擇條件後點擊查詢。"
                )
            else:
                # 備用預設站點，避免離線時無法操作
                station_dict = {
                    "臺北": "1000-臺北",
                    "板橋": "1020-板橋",
                    "桃園": "1080-桃園",
                    "中壢": "1100-中壢",
                    "新竹": "1210-新竹",
                    "臺中": "3300-臺中",
                    "彰化": "3360-彰化",
                    "嘉義": "4080-嘉義",
                    "臺南": "4220-臺南",
                    "高雄": "4400-高雄",
                    "花蓮": "7000-花蓮",
                    "臺東": "6000-臺東",
                }
                names = list(station_dict.keys())
                start_cb["values"] = names
                end_cb["values"] = names
                start_var.set("桃園")
                end_var.set("彰化")
                status_var.set("⚠️ 連線台鐵首頁逾時，已載入離線常用站點備援。")

        root.after(0, apply_stations)

    threading.Thread(target=worker, daemon=True).start()


# ==========================================
# 主視窗 UI 建構（明亮、現代設計、色彩豐富）
# ==========================================
root = tk.Tk()
root.title("🚄 台鐵列車時刻智慧查詢系統")
root.geometry("960x660")
root.minsize(860, 580)
root.configure(bg="#F0F4F8")  # 清爽淺藍灰背景

# 色彩定義
COLOR_PRIMARY = "#0066CC"  # 活力台鐵藍
COLOR_ACCENT = "#FF7A00"  # 亮橘點綴色
COLOR_SUCCESS = "#10B981"  # 翡翠綠（匯出按鈕）
COLOR_BG = "#F0F4F8"  # 主背景
COLOR_CARD = "#FFFFFF"  # 卡片純白背景
COLOR_TEXT_DARK = "#1E293B"  # 深石板灰文字
COLOR_BORDER = "#CBD5E1"

# ttk 現代化樣式設定
style = ttk.Style()
style.theme_use("clam")

style.configure(
    "TCombobox",
    fieldbackground="#FFFFFF",
    background="#E2E8F0",
    padding=6,
    font=("Microsoft JhengHei UI", 10),
)
style.configure(
    "Modern.Treeview",
    background="#FFFFFF",
    foreground=COLOR_TEXT_DARK,
    rowheight=34,
    fieldbackground="#FFFFFF",
    borderwidth=0,
    font=("Microsoft JhengHei UI", 10),
)
style.configure(
    "Modern.Treeview.Heading",
    background="#1E3A8A",
    foreground="#FFFFFF",
    relief="flat",
    padding=(8, 8),
    font=("Microsoft JhengHei UI", 10, "bold"),
)
style.map("Modern.Treeview.Heading", background=[("active", "#2563EB")])
style.map(
    "Modern.Treeview",
    background=[("selected", "#DBEAFE")],
    foreground=[("selected", "#1E3A8A")],
)

# 1. 頂部彩色橫幅 (Header Banner)
header_frame = tk.Frame(root, bg=COLOR_PRIMARY, height=72)
header_frame.pack(fill="x", side="top")
header_frame.pack_propagate(False)

title_box = tk.Frame(header_frame, bg=COLOR_PRIMARY)
title_box.pack(side="left", padx=24, pady=12)

tk.Label(
    title_box,
    text="🚄 台鐵列車時刻表查詢系統",
    font=("Microsoft JhengHei UI", 17, "bold"),
    bg=COLOR_PRIMARY,
    fg="#FFFFFF",
).pack(anchor="w")

tk.Label(
    title_box,
    text="即時連線台鐵官網 API • 動態驗證 • 一鍵匯出 CSV 報表",
    font=("Microsoft JhengHei UI", 9),
    bg=COLOR_PRIMARY,
    fg="#BAE6FD",
).pack(anchor="w")

# 2. 查詢條件白色卡片區塊 (Filter Card)
card_outer = tk.Frame(root, bg=COLOR_BG)
card_outer.pack(fill="x", padx=24, pady=(18, 12))

card_frame = tk.Frame(
    card_outer,
    bg=COLOR_CARD,
    highlightbackground=COLOR_BORDER,
    highlightthickness=1,
    padx=20,
    pady=16,
)
card_frame.pack(fill="x")

# 變數綁定
start_var = tk.StringVar(value="載入中...")
end_var = tk.StringVar(value="載入中...")
date_var = tk.StringVar(value=datetime.now().strftime("%Y/%m/%d"))
start_time_var = tk.StringVar(value="06:00")
end_time_var = tk.StringVar(value="23:59")
train_type_var = tk.StringVar(value="全部車種 (ALL)")

# 第一排：起點站、互換按鈕、終點站、乘車日期
row1 = tk.Frame(card_frame, bg=COLOR_CARD)
row1.pack(fill="x", pady=(0, 12))

# 起點站
col_start = tk.Frame(row1, bg=COLOR_CARD)
col_start.pack(side="left", padx=(0, 10))
tk.Label(
    col_start,
    text="📍 出發站",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_PRIMARY,
).pack(anchor="w", pady=(0, 4))
start_cb = ttk.Combobox(col_start, textvariable=start_var, width=14, state="readonly")
start_cb.pack()

# 互換按鈕
col_swap = tk.Frame(row1, bg=COLOR_CARD)
col_swap.pack(side="left", padx=6, pady=(18, 0))
swap_btn = tk.Button(
    col_swap,
    text="⇄ 互換",
    command=on_swap_stations,
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg="#EFF6FF",
    fg=COLOR_PRIMARY,
    activebackground="#DBEAFE",
    activeforeground=COLOR_PRIMARY,
    relief="flat",
    padx=10,
    pady=5,
    cursor="hand2",
)
swap_btn.pack()

# 終點站
col_end = tk.Frame(row1, bg=COLOR_CARD)
col_end.pack(side="left", padx=(10, 22))
tk.Label(
    col_end,
    text="🏁 抵達站",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_ACCENT,
).pack(anchor="w", pady=(0, 4))
end_cb = ttk.Combobox(col_end, textvariable=end_var, width=14, state="readonly")
end_cb.pack()

# 乘車日期
col_date = tk.Frame(row1, bg=COLOR_CARD)
col_date.pack(side="left", padx=(0, 22))
tk.Label(
    col_date,
    text="📅 乘車日期 (YYYY/MM/DD)",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_TEXT_DARK,
).pack(anchor="w", pady=(0, 4))
date_entry = tk.Entry(
    col_date,
    textvariable=date_var,
    width=16,
    font=("Microsoft JhengHei UI", 10),
    relief="solid",
    bd=1,
    highlightthickness=1,
    highlightcolor=COLOR_PRIMARY,
)
date_entry.pack(ipady=5)

# 車種篩選
col_type = tk.Frame(row1, bg=COLOR_CARD)
col_type.pack(side="left")
tk.Label(
    col_type,
    text="🚆 車種篩選",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_TEXT_DARK,
).pack(anchor="w", pady=(0, 4))
type_cb = ttk.Combobox(
    col_type,
    textvariable=train_type_var,
    values=[
        "全部車種 (ALL)",
        "對號列車 (自強/莒光/普悠瑪/太魯閣)",
        "非對號列車 (區間/區間快)",
    ],
    width=30,
    state="readonly",
)
type_cb.pack()

# 第二排：起始時間、結束時間、查詢與匯出按鈕
row2 = tk.Frame(card_frame, bg=COLOR_CARD)
row2.pack(fill="x")

time_options = [f"{h:02d}:00" for h in range(24)] + ["23:59"]

col_stime = tk.Frame(row2, bg=COLOR_CARD)
col_stime.pack(side="left", padx=(0, 16))
tk.Label(
    col_stime,
    text="⏰ 起始時間",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_TEXT_DARK,
).pack(anchor="w", pady=(0, 4))
stime_cb = ttk.Combobox(
    col_stime, textvariable=start_time_var, values=time_options, width=12
)
stime_cb.pack()

col_etime = tk.Frame(row2, bg=COLOR_CARD)
col_etime.pack(side="left", padx=(0, 24))
tk.Label(
    col_etime,
    text="⏱️ 結束時間",
    font=("Microsoft JhengHei UI", 9, "bold"),
    bg=COLOR_CARD,
    fg=COLOR_TEXT_DARK,
).pack(anchor="w", pady=(0, 4))
etime_cb = ttk.Combobox(
    col_etime, textvariable=end_time_var, values=time_options, width=12
)
etime_cb.pack()

# 右側操作按鈕群
btn_group = tk.Frame(row2, bg=COLOR_CARD)
btn_group.pack(side="right", pady=(14, 0))

export_btn = tk.Button(
    btn_group,
    text="📥 匯出 CSV",
    command=on_export_csv,
    font=("Microsoft JhengHei UI", 10, "bold"),
    bg=COLOR_SUCCESS,
    fg="#FFFFFF",
    activebackground="#059669",
    activeforeground="#FFFFFF",
    relief="flat",
    padx=16,
    pady=7,
    cursor="hand2",
)
export_btn.pack(side="right", padx=(10, 0))

search_btn = tk.Button(
    btn_group,
    text="🔍 立即查詢班次",
    command=on_search_click,
    font=("Microsoft JhengHei UI", 10, "bold"),
    bg=COLOR_ACCENT,
    fg="#FFFFFF",
    activebackground="#EA580C",
    activeforeground="#FFFFFF",
    relief="flat",
    padx=20,
    pady=7,
    cursor="hand2",
)
search_btn.pack(side="right")

# 3. 查詢結果表格卡片區塊 (Result Table Card)
table_outer = tk.Frame(root, bg=COLOR_BG)
table_outer.pack(fill="both", expand=True, padx=24, pady=(0, 12))

table_card = tk.Frame(
    table_outer, bg=COLOR_CARD, highlightbackground=COLOR_BORDER, highlightthickness=1
)
table_card.pack(fill="both", expand=True)

columns = ("train", "dep", "arr", "duration", "price", "note")
tree = ttk.Treeview(
    table_card, columns=columns, show="headings", style="Modern.Treeview"
)

tree.heading("train", text="車種 / 車次")
tree.heading("dep", text="出發時間")
tree.heading("arr", text="抵達時間")
tree.heading("duration", text="行駛時間")
tree.heading("price", text="全票票價")
tree.heading("note", text="備註")

tree.column("train", width=260, anchor="w")
tree.column("dep", width=100, anchor="center")
tree.column("arr", width=100, anchor="center")
tree.column("duration", width=110, anchor="center")
tree.column("price", width=100, anchor="center")
tree.column("note", width=100, anchor="w")

# 斑馬紋與亮點列車顏色標籤
tree.tag_configure("evenrow", background="#FFFFFF")
tree.tag_configure("oddrow", background="#F8FAFC")
tree.tag_configure(
    "expressrow", background="#FFF7ED", foreground="#9A3412"
)  # 普悠瑪/太魯閣/3000 暖橘淡底強調

scrollbar_y = ttk.Scrollbar(table_card, orient="vertical", command=tree.yview)
tree.configure(yscrollcommand=scrollbar_y.set)

tree.pack(side="left", fill="both", expand=True)
scrollbar_y.pack(side="right", fill="y")

# 4. 底部狀態列 (Status Bar)
status_var = tk.StringVar(value="準備就緒")
status_bar = tk.Frame(root, bg="#E2E8F0", height=32)
status_bar.pack(fill="x", side="bottom")
status_bar.pack_propagate(False)

tk.Label(
    status_bar,
    textvariable=status_var,
    font=("Microsoft JhengHei UI", 9),
    bg="#E2E8F0",
    fg=COLOR_TEXT_DARK,
    anchor="w",
).pack(side="left", padx=24, fill="y")

# 啟動背景載入站點並進入主迴圈
init_stations_async()
root.mainloop()
