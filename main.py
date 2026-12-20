import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import customtkinter as ctk

from database import HuiDatabase
from calculator import (
    format_vnd,
    format_cycle_duration,
    simulate_pick_at_period,
    summarize_chain_status,
)
from excel_exporter import export_to_excel
from ui_components import (
    InfoTip,
    ChainDialog,
    PeriodDialog,
    parse_money,
    calc_next_pay_date,
)

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


class HuiApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Quản Lý Hụi")
        self.geometry("1260x780")
        self.minsize(1060, 660)

        self.db = HuiDatabase()
        self.selected_chain_id = None
        self.selected_period_id = None
        self._sim_trace_paused = False
        self._sim_bid_chain_id = None
        self._sim_bid_last_min_bid = None

        self._setup_treeview_style()
        self._build_layout()
        self._ensure_sample_data_if_empty()
        self.refresh_all()

    def _setup_treeview_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background="#FFFFFF",
            foreground="#1E293B",
            rowheight=32,
            fieldbackground="#FFFFFF",
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background="#1E3A5F",
            foreground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            padding=(6, 7),
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", "#2B7DE9")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.map(
            "Treeview.Heading",
            background=[("active", "#152C4A")],
        )

    def _ensure_sample_data_if_empty(self):
        chains = self.db.get_all_chains()
        if not chains:
            cid = self.db.add_chain(
                name="Hụi Tháng 2 Triệu (Mẫu)",
                denomination=2_000_000,
                total_members=12,
                start_date="10/08/2026",
                cycle_type="Tháng",
                commission_type="fixed",
                commission_value=1_000_000,
                min_bid=200_000,
                bank_interest_rate=5.5,
                note="Dây mẫu - bạn có thể sửa hoặc xóa",
            )
            self.db.upsert_period(
                chain_id=cid,
                period_number=1,
                pay_date="10/08/2026",
                bid_amount=200_000,
                is_my_pick=0,
                my_status="Hụi sống",
                amount_paid=1_800_000,
                amount_received=0,
                winner_name="Chị Lan",
                note="Kỳ 1",
            )

    def _build_layout(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= SIDEBAR TRÁI =================
        sidebar = ctk.CTkFrame(self, width=275, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        side_head = ctk.CTkFrame(sidebar, fg_color="transparent")
        side_head.pack(fill="x", padx=14, pady=(16, 10))

        ctk.CTkLabel(
            side_head,
            text="Dây hụi của tôi",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(side="left")

        InfoTip(
            side_head,
            "Quản lý các dây hụi bạn đang tham gia.\n"
            "• Nhấn '+ Thêm dây hụi' để tạo dây mới.\n"
            "• Chọn một dây để xem lịch sử và đóng kỳ tiếp theo.",
            size=18,
        ).pack(side="right")

        ctk.CTkButton(
            sidebar,
            text="+ Thêm dây hụi",
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.open_add_chain_dialog,
        ).pack(fill="x", padx=14, pady=(0, 10))

        self.chain_list_frame = ctk.CTkScrollableFrame(
            sidebar, fg_color="transparent"
        )
        self.chain_list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.chain_buttons = {}

        # Thẻ tổng quan gọn ở đáy sidebar
        global_card = ctk.CTkFrame(sidebar, corner_radius=10)
        global_card.pack(fill="x", padx=14, pady=(4, 8))

        g_head = ctk.CTkFrame(global_card, fg_color="transparent")
        g_head.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            g_head,
            text="Tổng tất cả dây",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("gray40", "gray65"),
        ).pack(side="left")
        self.tip_global = InfoTip(g_head, text="", size=17)
        self.tip_global.pack(side="right")

        paid_row = ctk.CTkFrame(global_card, fg_color="transparent")
        paid_row.pack(fill="x", padx=12, pady=(2, 2))
        ctk.CTkLabel(
            paid_row, text="Đã đóng", font=ctk.CTkFont(size=12)
        ).pack(side="left")
        self.lbl_global_paid = ctk.CTkLabel(
            paid_row,
            text="0 đ",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#1D4ED8", "#60A5FA"),
        )
        self.lbl_global_paid.pack(side="right")

        rec_row = ctk.CTkFrame(global_card, fg_color="transparent")
        rec_row.pack(fill="x", padx=12, pady=(2, 10))
        ctk.CTkLabel(
            rec_row, text="Đã hốt", font=ctk.CTkFont(size=12)
        ).pack(side="left")
        self.lbl_global_received = ctk.CTkLabel(
            rec_row,
            text="0 đ",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#15803D", "#4ADE80"),
        )
        self.lbl_global_received.pack(side="right")

        ctk.CTkButton(
            sidebar,
            text="Xuất báo cáo Excel",
            fg_color="#1D6F42",
            hover_color="#145230",
            height=36,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.export_excel_report,
        ).pack(fill="x", padx=14, pady=(2, 14))

        # ================= MAIN CONTENT PHẢI =================
        main_area = ctk.CTkFrame(self, fg_color="transparent")
        main_area.grid(row=0, column=1, sticky="nsew", padx=14, pady=12)
        main_area.grid_rowconfigure(1, weight=1)
        main_area.grid_columnconfigure(0, weight=1)

        self.header_card = ctk.CTkFrame(main_area, corner_radius=12)
        self.header_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self._build_header_card()

        self.tabview = ctk.CTkTabview(main_area, corner_radius=12)
        self.tabview.grid(row=1, column=0, sticky="nsew")

        self.tab_history = self.tabview.add("Lịch sử đóng")
        self.tab_simulate = self.tabview.add("Dự tính hốt")
        self.tab_overview = self.tabview.add("Tổng hợp")

        self._build_tab_history()
        self._build_tab_simulate()
        self._build_tab_overview()

    # ================= HEADER CARD =================
    def _build_header_card(self):
        top_row = ctk.CTkFrame(self.header_card, fg_color="transparent")
        top_row.pack(fill="x", padx=16, pady=(14, 4))

        left_info = ctk.CTkFrame(top_row, fg_color="transparent")
        left_info.pack(side="left", fill="x", expand=True)

        self.lbl_chain_title = ctk.CTkLabel(
            left_info,
            text="Chưa có dây hụi",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.lbl_chain_title.pack(side="left")

        self.lbl_chain_status = ctk.CTkLabel(
            left_info,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#FEF3C7", "#422006"),
            text_color=("#B45309", "#FCD34D"),
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.lbl_chain_status.pack(side="left", padx=(10, 6))

        self.tip_chain_info = InfoTip(left_info, text="", size=18)
        self.tip_chain_info.pack(side="left")

        # Nút hành động chính bên phải Header
        right_actions = ctk.CTkFrame(top_row, fg_color="transparent")
        right_actions.pack(side="right")

        self.btn_header_pay = ctk.CTkButton(
            right_actions,
            text="+ Đóng kỳ tiếp",
            height=34,
            fg_color="#1E8449",
            hover_color="#145A32",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.open_add_period_dialog,
        )
        self.btn_header_pay.pack(side="left", padx=(0, 8))

        self.btn_edit_chain = ctk.CTkButton(
            right_actions,
            text="Sửa",
            width=60,
            height=34,
            fg_color=("gray82", "#334155"),
            hover_color=("gray72", "#475569"),
            text_color=("#1E293B", "#F8FAFC"),
            command=self.open_edit_chain_dialog,
        )
        self.btn_edit_chain.pack(side="left", padx=(0, 6))

        self.btn_del_chain = ctk.CTkButton(
            right_actions,
            text="Xóa",
            width=58,
            height=34,
            fg_color=("#FEE2E2", "#451A1A"),
            hover_color=("#FECACA", "#7F1D1D"),
            text_color=("#B91C1C", "#FCA5A5"),
            command=self.delete_selected_chain,
        )
        self.btn_del_chain.pack(side="left")

        # Dòng thông số tóm tắt siêu gọn
        self.lbl_chain_meta = ctk.CTkLabel(
            self.header_card,
            text="Nhấn '+ Thêm dây hụi' ở cột bên trái để bắt đầu.",
            font=ctk.CTkFont(size=12),
            text_color=("gray45", "gray65"),
        )
        self.lbl_chain_meta.pack(anchor="w", padx=16, pady=(0, 10))

        # 4 thẻ chỉ số gọn nhẹ (chỉ Tiêu đề + ? + Số lớn)
        stats_row = ctk.CTkFrame(self.header_card, fg_color="transparent")
        stats_row.pack(fill="x", padx=12, pady=(0, 12))
        for i in range(4):
            stats_row.grid_columnconfigure(i, weight=1, uniform="kpi")

        self.card_paid, self.tip_paid, _ = self._create_kpi_box(
            stats_row, 0, "Đã đóng", "0 đ", ("#1D4ED8", "#60A5FA")
        )
        self.card_periods, self.tip_periods, prog_box = self._create_kpi_box(
            stats_row, 1, "Tiến độ", "0 / 0 kỳ", ("#7C3AED", "#A78BFA"), with_bar=True
        )
        self.progress_bar = prog_box
        self.card_avg_bid, self.tip_avg_bid, _ = self._create_kpi_box(
            stats_row, 2, "Thăm trung bình", "0 đ", ("#C2410C", "#FB923C")
        )
        self.card_remain, self.tip_remain, _ = self._create_kpi_box(
            stats_row, 3, "Dự kiến còn đóng", "0 đ", ("#0F766E", "#2DD4BF")
        )

    def _create_kpi_box(self, parent, col, title, default_val, color, with_bar=False):
        box = ctk.CTkFrame(
            parent, corner_radius=9, fg_color=("#F8FAFC", "#1E293B")
        )
        box.grid(row=0, column=col, sticky="nsew", padx=4)

        head = ctk.CTkFrame(box, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(9, 2))

        ctk.CTkLabel(
            head,
            text=title,
            font=ctk.CTkFont(size=12),
            text_color=("gray45", "gray65"),
        ).pack(side="left")

        tip = InfoTip(head, text="", size=16)
        tip.pack(side="right")

        val_lbl = ctk.CTkLabel(
            box,
            text=default_val,
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=color,
        )
        val_lbl.pack(anchor="w", padx=12, pady=(0, 6 if with_bar else 10))

        bar = None
        if with_bar:
            bar = ctk.CTkProgressBar(box, height=6, corner_radius=3)
            bar.set(0)
            bar.pack(fill="x", padx=12, pady=(0, 9))

        return val_lbl, tip, bar

    # ================= TAB 1: LỊCH SỬ ĐÓNG =================
    def _build_tab_history(self):
        self.tab_history.grid_columnconfigure(0, weight=1)
        self.tab_history.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(self.tab_history, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 8))

        left_bar = ctk.CTkFrame(toolbar, fg_color="transparent")
        left_bar.pack(side="left")

        ctk.CTkLabel(
            left_bar,
            text="Các kỳ đã đóng",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")

        InfoTip(
            left_bar,
            "• Cột 'Tiền đóng' là số tiền đóng riêng của kỳ đó.\n"
            "• Cột 'Lũy kế' đã tự cộng tiền thảo đóng 1 lần ở Kỳ 1.\n"
            "• Nhấp đúp vào một dòng bất kỳ để chỉnh sửa nhanh.",
            size=17,
        ).pack(side="left", padx=(6, 0))

        right_bar = ctk.CTkFrame(toolbar, fg_color="transparent")
        right_bar.pack(side="right")

        self.btn_edit_period = ctk.CTkButton(
            right_bar,
            text="Sửa kỳ",
            width=78,
            height=34,
            fg_color=("gray82", "#334155"),
            hover_color=("gray72", "#475569"),
            text_color=("#1E293B", "#F8FAFC"),
            state="disabled",
            command=self.open_edit_period_dialog,
        )
        self.btn_edit_period.pack(side="left", padx=(0, 6))

        self.btn_del_period = ctk.CTkButton(
            right_bar,
            text="Xóa kỳ",
            width=74,
            height=34,
            fg_color=("#FEE2E2", "#451A1A"),
            hover_color=("#FECACA", "#7F1D1D"),
            text_color=("#B91C1C", "#FCA5A5"),
            state="disabled",
            command=self.delete_selected_period,
        )
        self.btn_del_period.pack(side="left", padx=(0, 10))

        self.btn_add_period = ctk.CTkButton(
            right_bar,
            text="+ Đóng Kỳ 1",
            height=34,
            fg_color="#1E8449",
            hover_color="#145A32",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.open_add_period_dialog,
        )
        self.btn_add_period.pack(side="left")

        # Khung bảng full-width
        table_wrap = ctk.CTkFrame(self.tab_history, corner_radius=8)
        table_wrap.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 6))
        table_wrap.grid_rowconfigure(0, weight=1)
        table_wrap.grid_columnconfigure(0, weight=1)

        cols = (
            "period",
            "date",
            "status",
            "bid",
            "paid",
            "cumulative",
            "received",
            "winner",
            "note",
        )
        self.tree_periods = ttk.Treeview(
            table_wrap, columns=cols, show="headings", selectmode="browse"
        )
        headers = {
            "period": ("Kỳ", 65, "center"),
            "date": ("Ngày đóng", 105, "center"),
            "status": ("Trạng thái", 100, "center"),
            "bid": ("Giá thăm", 110, "e"),
            "paid": ("Tiền đóng", 120, "e"),
            "cumulative": ("Lũy kế", 130, "e"),
            "received": ("Tiền hốt", 120, "e"),
            "winner": ("Người hốt", 120, "w"),
            "note": ("Ghi chú", 160, "w"),
        }
        for col, (text, width, anchor) in headers.items():
            self.tree_periods.heading(col, text=text)
            self.tree_periods.column(col, width=width, anchor=anchor)

        self.tree_periods.tag_configure("odd", background="#F8FAFC")
        self.tree_periods.tag_configure("even", background="#FFFFFF")
        self.tree_periods.tag_configure(
            "my_pick", background="#DCFCE7", foreground="#14532D"
        )
        self.tree_periods.tag_configure(
            "dead", background="#FEF2F2", foreground="#991B1B"
        )

        vsb = ttk.Scrollbar(
            table_wrap, orient="vertical", command=self.tree_periods.yview
        )
        self.tree_periods.configure(yscrollcommand=vsb.set)
        self.tree_periods.grid(
            row=0, column=0, sticky="nsew", padx=(8, 0), pady=8
        )
        vsb.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)

        self.tree_periods.bind("<<TreeviewSelect>>", self._on_period_row_selected)
        self.tree_periods.bind("<Double-1>", lambda _e: self.open_edit_period_dialog())

        # Thanh gợi ý khi chưa có kỳ nào
        self.lbl_empty_history = ctk.CTkLabel(
            table_wrap,
            text="Chưa có kỳ đóng nào. Nhấn '+ Đóng Kỳ 1' ở góc trên phải để ghi nhận.",
            font=ctk.CTkFont(size=13),
            text_color=("gray45", "gray65"),
        )

    # ================= TAB 2: DỰ TÍNH HỐT =================
    def _build_tab_simulate(self):
        self.tab_simulate.grid_columnconfigure(0, weight=1)
        self.tab_simulate.grid_rowconfigure(2, weight=1)

        # Thanh điều khiển gọn
        ctrl = ctk.CTkFrame(self.tab_simulate, corner_radius=8)
        ctrl.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 8))

        ctk.CTkLabel(
            ctrl, text="Kỳ dự định hốt:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(14, 6), pady=10)

        self.cmb_sim_period = ctk.CTkOptionMenu(
            ctrl, width=90, height=32, values=["1"], command=lambda _: self.run_simulation()
        )
        self.cmb_sim_period.pack(side="left", padx=(0, 18), pady=10)

        ctk.CTkLabel(
            ctrl, text="Giá thăm tính hốt:", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="left", padx=(0, 6), pady=10)

        self.var_sim_bid = tk.StringVar(value="0")
        self.ent_sim_bid = ctk.CTkEntry(
            ctrl,
            width=120,
            height=32,
            placeholder_text="Giá sàn...",
            textvariable=self.var_sim_bid,
        )
        self.ent_sim_bid.pack(side="left", padx=(0, 6), pady=10)
        self.var_sim_bid.trace_add("write", self._on_sim_bid_change)

        InfoTip(
            ctrl,
            "Mặc định tự động lấy theo Giá sàn của dây hụi.\n"
            "Bạn có thể sửa thử mức khác; các kỳ đã đóng ở tab 'Lịch sử đóng' vẫn giữ nguyên số thực tế.",
            size=17,
        ).pack(side="left", padx=(0, 16), pady=10)

        self.var_show_bank = tk.IntVar(value=0)
        self.chk_show_bank = ctk.CTkCheckBox(
            ctrl,
            text="So sánh lãi NH",
            variable=self.var_show_bank,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_toggle_bank_compare,
        )
        self.chk_show_bank.pack(side="left", padx=(0, 4), pady=10)

        InfoTip(
            ctrl,
            "Tích chọn nếu muốn so sánh với lãi gửi tiết kiệm ngân hàng.\n"
            "Chỉ hiển thị cho các kỳ hốt có lời (kỳ lỗ là hốt cần tiền nên bỏ qua).",
            size=17,
        ).pack(side="left", padx=(0, 10), pady=10)

        self.lbl_sim_fixed_badge = ctk.CTkLabel(
            ctrl,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#DCFCE7", "#14532D"),
            text_color=("#15803D", "#86EFAC"),
            corner_radius=6,
            padx=10,
            pady=4,
        )
        self.lbl_sim_fixed_badge.pack(side="right", padx=14, pady=10)

        # Thẻ kết quả (mặc định 2 thẻ: Thực nhận & Lời/Lỗ; thẻ 3 So với NH chỉ hiện khi tích check)
        self.sim_cards_frame = ctk.CTkFrame(self.tab_simulate, fg_color="transparent")
        self.sim_cards_frame.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 8))
        self.sim_cards_frame.grid_columnconfigure(0, weight=1, uniform="sim")
        self.sim_cards_frame.grid_columnconfigure(1, weight=1, uniform="sim")

        # Card 1: Tiền hốt nhận
        c1 = ctk.CTkFrame(self.sim_cards_frame, corner_radius=10)
        c1.grid(row=0, column=0, sticky="nsew", padx=4)
        c1_h = ctk.CTkFrame(c1, fg_color="transparent")
        c1_h.pack(fill="x", padx=14, pady=(10, 2))
        self.lbl_sim_c1_title = ctk.CTkLabel(
            c1_h, text="Thực nhận lúc hốt", font=ctk.CTkFont(size=12, weight="bold"), text_color=("gray45", "gray65")
        )
        self.lbl_sim_c1_title.pack(side="left")
        self.tip_sim_c1 = InfoTip(c1_h, text="", size=16)
        self.tip_sim_c1.pack(side="right")

        self.lbl_sim_net = ctk.CTkLabel(
            c1, text="0 đ", font=ctk.CTkFont(size=20, weight="bold"), text_color=("#15803D", "#4ADE80")
        )
        self.lbl_sim_net.pack(anchor="w", padx=14, pady=(0, 4))
        self.lbl_sim_c1_sub1 = ctk.CTkLabel(c1, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c1_sub1.pack(anchor="w", padx=14, pady=1)
        self.lbl_sim_c1_sub2 = ctk.CTkLabel(c1, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c1_sub2.pack(anchor="w", padx=14, pady=(1, 10))

        # Card 2: Lời / Lỗ cuối dây
        c2 = ctk.CTkFrame(self.sim_cards_frame, corner_radius=10)
        c2.grid(row=0, column=1, sticky="nsew", padx=4)
        c2_h = ctk.CTkFrame(c2, fg_color="transparent")
        c2_h.pack(fill="x", padx=14, pady=(10, 2))
        self.lbl_sim_c2_title = ctk.CTkLabel(
            c2_h, text="Lời / Lỗ cuối dây", font=ctk.CTkFont(size=12, weight="bold"), text_color=("gray45", "gray65")
        )
        self.lbl_sim_c2_title.pack(side="left")
        self.tip_sim_c2 = InfoTip(c2_h, text="", size=16)
        self.tip_sim_c2.pack(side="right")

        c2_val_row = ctk.CTkFrame(c2, fg_color="transparent")
        c2_val_row.pack(fill="x", padx=14, pady=(0, 4))
        self.lbl_sim_profit = ctk.CTkLabel(
            c2_val_row, text="0 đ", font=ctk.CTkFont(size=20, weight="bold"), text_color=("#1D4ED8", "#60A5FA")
        )
        self.lbl_sim_profit.pack(side="left")
        self.lbl_sim_roi_badge = ctk.CTkLabel(
            c2_val_row,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#DCFCE7", "#14532D"),
            text_color=("#15803D", "#86EFAC"),
            corner_radius=6,
            padx=7,
            pady=2,
        )

        self.lbl_sim_c2_sub1 = ctk.CTkLabel(c2, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c2_sub1.pack(anchor="w", padx=14, pady=1)
        self.lbl_sim_c2_sub2 = ctk.CTkLabel(c2, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c2_sub2.pack(anchor="w", padx=14, pady=(1, 10))

        # Card 3: So với ngân hàng (ẩn mặc định)
        self.sim_card_bank = ctk.CTkFrame(self.sim_cards_frame, corner_radius=10)
        c3_h = ctk.CTkFrame(self.sim_card_bank, fg_color="transparent")
        c3_h.pack(fill="x", padx=14, pady=(10, 2))
        self.lbl_sim_c3_title = ctk.CTkLabel(
            c3_h, text="So với gửi ngân hàng", font=ctk.CTkFont(size=12, weight="bold"), text_color=("gray45", "gray65")
        )
        self.lbl_sim_c3_title.pack(side="left")
        self.tip_sim_c3 = InfoTip(c3_h, text="", size=16)
        self.tip_sim_c3.pack(side="right")

        c3_val_row = ctk.CTkFrame(self.sim_card_bank, fg_color="transparent")
        c3_val_row.pack(fill="x", padx=14, pady=(0, 4))
        self.lbl_sim_vs_bank = ctk.CTkLabel(
            c3_val_row, text="—", font=ctk.CTkFont(size=20, weight="bold"), text_color=("gray50", "gray60")
        )
        self.lbl_sim_vs_bank.pack(side="left")
        self.lbl_sim_bank_rate_badge = ctk.CTkLabel(
            c3_val_row,
            text="",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#DBEAFE", "#1E3A5F"),
            text_color=("#1D4ED8", "#93C5FD"),
            corner_radius=6,
            padx=7,
            pady=2,
        )

        self.lbl_sim_c3_sub1 = ctk.CTkLabel(self.sim_card_bank, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c3_sub1.pack(anchor="w", padx=14, pady=1)
        self.lbl_sim_c3_sub2 = ctk.CTkLabel(self.sim_card_bank, text="", font=ctk.CTkFont(size=12))
        self.lbl_sim_c3_sub2.pack(anchor="w", padx=14, pady=(1, 10))

        # Bảng mô phỏng tất cả các kỳ
        tbl_frame = ctk.CTkFrame(self.tab_simulate, corner_radius=8)
        tbl_frame.grid(row=2, column=0, sticky="nsew", padx=6, pady=(0, 6))
        tbl_frame.grid_rowconfigure(1, weight=1)
        tbl_frame.grid_columnconfigure(0, weight=1)

        tbl_head = ctk.CTkFrame(tbl_frame, fg_color="transparent")
        tbl_head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))

        ctk.CTkLabel(
            tbl_head,
            text="Mô phỏng từng kỳ",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.tip_sim_table = InfoTip(tbl_head, text="", size=17)
        self.tip_sim_table.pack(side="left", padx=(6, 0))

        self.lbl_sim_insight = ctk.CTkLabel(
            tbl_head,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#1D4ED8", "#93C5FD"),
        )
        self.lbl_sim_insight.pack(side="right")

        self.sim_cols_base = (
            "k",
            "bid_used",
            "net_rec",
            "paid_living",
            "net_cash_at_pick",
            "total_paid",
            "profit",
            "roi_yr",
        )
        self.sim_cols_all = self.sim_cols_base + ("vs_bank",)
        self.tree_sim = ttk.Treeview(
            tbl_frame, columns=self.sim_cols_all, show="headings", selectmode="browse"
        )
        sim_headers = {
            "k": ("Kỳ", 100, "center"),
            "bid_used": ("Giá thăm", 105, "e"),
            "net_rec": ("Thực nhận", 115, "e"),
            "paid_living": ("Đã đóng", 110, "e"),
            "net_cash_at_pick": ("Dư lúc hốt", 115, "e"),
            "total_paid": ("Tổng đóng", 115, "e"),
            "profit": ("Lời / Lỗ", 110, "e"),
            "roi_yr": ("Lãi/năm", 78, "e"),
            "vs_bank": ("So với NH", 115, "e"),
        }
        for col, (text, width, anchor) in sim_headers.items():
            self.tree_sim.heading(col, text=text)
            self.tree_sim.column(col, width=width, anchor=anchor)

        self.tree_sim.tag_configure("past", foreground="#64748B", background="#F8FAFC")
        self.tree_sim.tag_configure("picked", foreground="#065F46", background="#D1FAE5")
        self.tree_sim.tag_configure("profitable", foreground="#14532D", background="#ECFDF5")
        self.tree_sim.tag_configure("loss", foreground="#991B1B", background="#FEF2F2")

        sim_vsb = ttk.Scrollbar(
            tbl_frame, orient="vertical", command=self.tree_sim.yview
        )
        self.tree_sim.configure(yscrollcommand=sim_vsb.set)
        self.tree_sim.grid(
            row=1, column=0, sticky="nsew", padx=(10, 0), pady=(0, 10)
        )
        sim_vsb.grid(row=1, column=1, sticky="ns", padx=(0, 10), pady=(0, 10))
        self.tree_sim.bind("<<TreeviewSelect>>", self._on_sim_row_selected)
        self._apply_bank_compare_visibility()

    # ================= TAB 3: TỔNG HỢP =================
    def _build_tab_overview(self):
        self.tab_overview.grid_columnconfigure(0, weight=1)
        self.tab_overview.grid_rowconfigure(1, weight=1)

        ov_head = ctk.CTkFrame(self.tab_overview, fg_color="transparent")
        ov_head.grid(row=0, column=0, columnspan=2, sticky="ew", padx=10, pady=(8, 6))

        ctk.CTkLabel(
            ov_head,
            text="Tổng hợp các dây hụi",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")

        InfoTip(
            ov_head,
            "Tổng hợp dòng tiền toàn bộ dây hụi đang theo dõi.\n"
            "• Tổng đóng = Tiền các kỳ + Tiền thảo đầu kỳ.\n"
            "• Nhấp đúp vào một dây để mở nhanh tab Lịch sử đóng của dây đó.",
            size=17,
        ).pack(side="left", padx=(6, 0))

        ov_cols = (
            "name",
            "denom",
            "progress",
            "paid_only",
            "comm_paid",
            "total_paid",
            "total_rec",
            "remain_est",
            "status",
        )
        self.tree_overview = ttk.Treeview(
            self.tab_overview, columns=ov_cols, show="headings", selectmode="browse"
        )
        ov_headers = {
            "name": ("Tên dây", 180, "w"),
            "denom": ("Mệnh giá", 105, "e"),
            "progress": ("Tiến độ", 75, "center"),
            "paid_only": ("Tiền kỳ", 115, "e"),
            "comm_paid": ("Thảo", 100, "e"),
            "total_paid": ("Tổng đóng", 120, "e"),
            "total_rec": ("Đã hốt", 115, "e"),
            "remain_est": ("Còn đóng", 120, "e"),
            "status": ("Trạng thái", 125, "center"),
        }
        for col, (text, width, anchor) in ov_headers.items():
            self.tree_overview.heading(col, text=text)
            self.tree_overview.column(col, width=width, anchor=anchor)

        self.tree_overview.tag_configure("odd", background="#F8FAFC")
        self.tree_overview.tag_configure("even", background="#FFFFFF")
        self.tree_overview.tag_configure(
            "total_row", background="#DBEAFE", foreground="#1E3A8A", font=("Segoe UI", 10, "bold")
        )

        ov_vsb = ttk.Scrollbar(
            self.tab_overview, orient="vertical", command=self.tree_overview.yview
        )
        self.tree_overview.configure(yscrollcommand=ov_vsb.set)
        self.tree_overview.grid(
            row=1, column=0, sticky="nsew", padx=(10, 0), pady=(0, 10)
        )
        ov_vsb.grid(row=1, column=1, sticky="ns", padx=(0, 10), pady=(0, 10))
        self.tree_overview.bind("<Double-1>", self._on_overview_double_click)

    # ================= ĐỒNG BỘ DỮ LIỆU & HIỂN THỊ =================
    @staticmethod
    def _short_status(raw_status: str) -> tuple:
        """Trả về (nhãn ngắn, màu nền (light, dark), màu chữ (light, dark))."""
        if "mãn" in raw_status.lower():
            return ("Đã mãn", ("#E2E8F0", "#334155"), ("#475569", "#CBD5E1"))
        if "hốt" in raw_status.lower():
            return ("Đã hốt", ("#DCFCE7", "#14532D"), ("#15803D", "#86EFAC"))
        return ("Đang chạy", ("#DBEAFE", "#1E3A5F"), ("#1D4ED8", "#93C5FD"))

    def refresh_all(self):
        chains = self.db.get_all_chains()
        if chains and (
            self.selected_chain_id is None
            or not any(c["id"] == self.selected_chain_id for c in chains)
        ):
            self.selected_chain_id = chains[0]["id"]
        elif not chains:
            self.selected_chain_id = None

        self._render_sidebar_chains(chains)
        self._render_selected_chain()
        self._render_overview_tab(chains)

    def _render_sidebar_chains(self, chains):
        for w in self.chain_list_frame.winfo_children():
            w.destroy()
        self.chain_buttons.clear()

        total_paid_all = 0.0
        total_paid_only_all = 0.0
        total_comm_all = 0.0
        total_rec_all = 0.0

        for ch in chains:
            cid = ch["id"]
            periods = self.db.get_periods(cid)
            summary = summarize_chain_status(ch, periods)
            total_paid_all += summary["total_paid_so_far"]
            total_paid_only_all += summary["periods_paid_only"]
            total_comm_all += summary["commission_paid"]
            total_rec_all += summary["total_received_so_far"]

            is_sel = cid == self.selected_chain_id
            fg = ("#1E40AF", "#1F538D") if is_sel else ("#FFFFFF", "#1E293B")
            hover = ("#1E3A8A", "#17406D") if is_sel else ("#F1F5F9", "#283548")
            text_col = "#FFFFFF" if is_sel else ("#1E293B", "#E2E8F0")
            border_col = ("#2563EB", "#3B8ED0") if is_sel else ("#E2E8F0", "#334155")

            btn_text = (
                f"{ch['name']}\n"
                f"{format_vnd(ch['denomination'])}  •  {summary['periods_paid']}/{ch['total_members']} kỳ"
            )
            btn = ctk.CTkButton(
                self.chain_list_frame,
                text=btn_text,
                anchor="w",
                height=54,
                corner_radius=9,
                fg_color=fg,
                hover_color=hover,
                text_color=text_col,
                border_width=1,
                border_color=border_col,
                font=ctk.CTkFont(size=12, weight="bold" if is_sel else "normal"),
                command=lambda c_id=cid: self.select_chain(c_id),
            )
            btn.pack(fill="x", pady=4)
            self.chain_buttons[cid] = btn

        if not chains:
            ctk.CTkLabel(
                self.chain_list_frame,
                text="Chưa có dây nào.\nBấm '+ Thêm dây hụi' ở trên.",
                font=ctk.CTkFont(size=12),
                text_color=("gray50", "gray60"),
                justify="center",
            ).pack(pady=30)

        self.lbl_global_paid.configure(text=format_vnd(total_paid_all))
        self.lbl_global_received.configure(text=format_vnd(total_rec_all))
        self.tip_global.set_text(
            f"Đang theo dõi: {len(chains)} dây hụi\n"
            f"• Tiền đóng các kỳ: {format_vnd(total_paid_only_all)}\n"
            f"• Tiền thảo đầu kỳ: {format_vnd(total_comm_all)}\n"
            f"• Tổng đã đóng: {format_vnd(total_paid_all)}\n"
            f"• Tổng đã hốt: {format_vnd(total_rec_all)}"
        )

    def select_chain(self, chain_id: int):
        self.selected_chain_id = chain_id
        self.selected_period_id = None
        self.refresh_all()

    def _render_selected_chain(self):
        self.selected_period_id = None
        self._update_period_action_buttons()

        if not self.selected_chain_id:
            self.lbl_chain_title.configure(text="Chưa có dây hụi")
            self.lbl_chain_status.configure(text="", fg_color="transparent")
            self.tip_chain_info.set_text("")
            self.lbl_chain_meta.configure(
                text="Nhấn '+ Thêm dây hụi' ở cột bên trái để bắt đầu."
            )
            self.btn_header_pay.configure(state="disabled", text="+ Đóng kỳ tiếp")
            self.btn_edit_chain.configure(state="disabled")
            self.btn_del_chain.configure(state="disabled")
            self.btn_add_period.configure(state="disabled", text="+ Đóng Kỳ 1")
            self.card_paid.configure(text="0 đ")
            self.card_periods.configure(text="0 / 0 kỳ")
            self.progress_bar.set(0)
            self.card_avg_bid.configure(text="0 đ")
            self.card_remain.configure(text="0 đ")
            for item in self.tree_periods.get_children():
                self.tree_periods.delete(item)
            for item in self.tree_sim.get_children():
                self.tree_sim.delete(item)
            return

        self.btn_edit_chain.configure(state="normal")
        self.btn_del_chain.configure(state="normal")

        chain = self.db.get_chain(self.selected_chain_id)
        periods = self.db.get_periods(self.selected_chain_id)
        summary = summarize_chain_status(chain, periods)
        N = int(chain["total_members"])

        # Header title & status badge
        self.lbl_chain_title.configure(text=chain["name"])
        short_st, st_bg, st_fg = self._short_status(chain["status"])
        self.lbl_chain_status.configure(text=short_st, fg_color=st_bg, text_color=st_fg)

        min_bid_val = float(chain.get("min_bid", 0.0))
        bank_rate_num = float(chain.get("bank_interest_rate", 5.5))
        bank_rate_str = f"{bank_rate_num:.2f}".rstrip("0").rstrip(".")

        comm_val = summary["commission_period_1"]
        self.lbl_chain_meta.configure(
            text=(
                f"{format_vnd(chain['denomination'])} / phần  •  "
                f"Giá sàn: {format_vnd(min_bid_val)}  •  "
                f"{N} kỳ ({chain['cycle_type']})  •  "
                f"Thảo: {format_vnd(comm_val)}"
            )
        )

        note_line = f"\n• Ghi chú: {chain['note']}" if chain.get("note") else ""
        self.tip_chain_info.set_text(
            f"Thông tin chi tiết dây hụi:\n"
            f"• Ngày mở: {chain['start_date']}\n"
            f"• Chu kỳ khui: {chain['cycle_type']}\n"
            f"• Giá sàn thấp nhất: {format_vnd(min_bid_val)}\n"
            f"• Tiền thảo (đóng 1 lần Kỳ 1): {format_vnd(comm_val)}\n"
            f"• Lãi NH tham chiếu: {bank_rate_str}%/năm"
            f"{note_line}"
        )

        # Nút đóng kỳ tiếp theo (rất rõ ràng ở cả Header và Tab 1)
        existing_nums = {int(p["period_number"]) for p in periods}
        if len(existing_nums) >= N:
            self.btn_header_pay.configure(text="Đã mãn hụi", state="disabled")
            self.btn_add_period.configure(text=f"Đã đủ {N}/{N} kỳ", state="disabled")
        else:
            next_num = 1
            while next_num in existing_nums and next_num < N:
                next_num += 1
            next_date = calc_next_pay_date(chain, periods, next_num)
            self.btn_header_pay.configure(
                text=f"+ Đóng Kỳ {next_num}", state="normal"
            )
            self.btn_add_period.configure(
                text=f"+ Đóng Kỳ {next_num} ({next_date})", state="normal"
            )

        # 4 thẻ KPI & tooltips chi tiết
        self.card_paid.configure(text=format_vnd(summary["total_paid_so_far"]))
        self.tip_paid.set_text(
            f"Tổng tiền thực chi cho dây này:\n"
            f"• Tiền các kỳ đã đóng: {format_vnd(summary['periods_paid_only'])}\n"
            f"• Tiền thảo đầu kỳ: {format_vnd(summary['commission_paid'])}"
        )

        self.card_periods.configure(text=f"{summary['periods_paid']} / {N} kỳ")
        self.progress_bar.set(min(1.0, summary["periods_paid"] / max(1, N)))
        self.tip_periods.set_text(
            f"Đã đóng {summary['periods_paid']} kỳ, còn lại {summary['remaining_periods']} kỳ chưa khui."
        )

        self.card_avg_bid.configure(text=format_vnd(summary["avg_bid"]))
        self.tip_avg_bid.set_text(
            f"Giá bỏ thăm trung bình các kỳ hụi sống đã đóng.\n"
            f"Mức thăm sàn tối thiểu của dây: {format_vnd(min_bid_val)}."
        )

        self.card_remain.configure(text=format_vnd(summary["remaining_payable_est"]))
        if summary["has_picked"]:
            rem_tip = (
                f"Bạn đã hốt ở Kỳ {summary['picked_period_num']}.\n"
                f"Các kỳ còn lại đóng hụi chết nguyên mệnh giá ({format_vnd(chain['denomination'])}/kỳ)."
            )
        else:
            rem_tip = (
                "Ước tính số tiền cần đóng cho các kỳ còn lại dựa trên giá thăm trung bình.\n"
                "(Không phát sinh thêm tiền thảo ở các kỳ sau.)"
            )
        self.tip_remain.set_text(rem_tip)

        # Đổ bảng Lịch sử đóng
        for item in self.tree_periods.get_children():
            self.tree_periods.delete(item)

        if not periods:
            self.lbl_empty_history.place(relx=0.5, rely=0.52, anchor="center")
        else:
            self.lbl_empty_history.place_forget()

        cumulative = float(summary["commission_paid"])
        for idx, p in enumerate(periods):
            cumulative += float(p["amount_paid"])
            if int(p["is_my_pick"]) == 1:
                tag = "my_pick"
            elif p["my_status"] == "Hụi chết":
                tag = "dead"
            else:
                tag = "even" if idx % 2 == 0 else "odd"

            self.tree_periods.insert(
                "",
                "end",
                iid=str(p["id"]),
                tags=(tag,),
                values=(
                    f"Kỳ {p['period_number']}",
                    p["pay_date"],
                    p["my_status"],
                    format_vnd(p["bid_amount"]),
                    format_vnd(p["amount_paid"]),
                    format_vnd(cumulative),
                    format_vnd(p["amount_received"])
                    if float(p["amount_received"]) > 0
                    else "—",
                    p.get("winner_name", ""),
                    p.get("note", ""),
                ),
            )

        # Cập nhật Tab 2 (Dự tính hốt)
        period_options = [str(k) for k in range(1, N + 1)]
        self.cmb_sim_period.configure(values=period_options)
        if summary["has_picked"] and summary["picked_period_num"] > 0:
            default_sim_p = summary["picked_period_num"]
        else:
            default_sim_p = min(N, summary["periods_paid"] + 1)
        self.cmb_sim_period.set(str(default_sim_p))

        # Tự động điền đúng Giá sàn của dây khi đổi dây hoặc cập nhật giá sàn
        if (
            self._sim_bid_chain_id != self.selected_chain_id
            or self._sim_bid_last_min_bid != min_bid_val
        ):
            self._sim_trace_paused = True
            self.var_sim_bid.set(f"{min_bid_val:,.0f}" if min_bid_val > 0 else "0")
            self._sim_trace_paused = False
            self._sim_bid_chain_id = self.selected_chain_id
            self._sim_bid_last_min_bid = min_bid_val

        self.run_simulation()

    def _render_overview_tab(self, chains):
        for item in self.tree_overview.get_children():
            self.tree_overview.delete(item)

        tot_periods_only = 0.0
        tot_comm = 0.0
        tot_paid = 0.0
        tot_rec = 0.0
        tot_rem = 0.0

        for idx, ch in enumerate(chains):
            periods = self.db.get_periods(ch["id"])
            s = summarize_chain_status(ch, periods)
            tot_periods_only += s["periods_paid_only"]
            tot_comm += s["commission_paid"]
            tot_paid += s["total_paid_so_far"]
            tot_rec += s["total_received_so_far"]
            tot_rem += s["remaining_payable_est"]
            short_st, _, _ = self._short_status(ch["status"])
            tag = "even" if idx % 2 == 0 else "odd"

            self.tree_overview.insert(
                "",
                "end",
                iid=f"chain_{ch['id']}",
                tags=(tag,),
                values=(
                    ch["name"],
                    format_vnd(ch["denomination"]),
                    f"{s['periods_paid']}/{ch['total_members']}",
                    format_vnd(s["periods_paid_only"]),
                    format_vnd(s["commission_paid"]),
                    format_vnd(s["total_paid_so_far"]),
                    format_vnd(s["total_received_so_far"]),
                    format_vnd(s["remaining_payable_est"]),
                    short_st,
                ),
            )

        if chains:
            self.tree_overview.insert(
                "",
                "end",
                iid="total_row",
                values=(
                    f"TỔNG CỘNG ({len(chains)} dây)",
                    "—",
                    "—",
                    format_vnd(tot_periods_only),
                    format_vnd(tot_comm),
                    format_vnd(tot_paid),
                    format_vnd(tot_rec),
                    format_vnd(tot_rem),
                    "—",
                ),
                tags=("total_row",),
            )

    def _on_overview_double_click(self, _event=None):
        sel = self.tree_overview.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("chain_"):
            cid = int(iid.replace("chain_", ""))
            self.select_chain(cid)
            self.tabview.set("Lịch sử đóng")

    # ================= XỬ LÝ KỲ ĐÓNG (DIALOG) =================
    def _update_period_action_buttons(self):
        state = "normal" if self.selected_period_id else "disabled"
        self.btn_edit_period.configure(state=state)
        self.btn_del_period.configure(state=state)

    def _on_period_row_selected(self, _event=None):
        sel = self.tree_periods.selection()
        self.selected_period_id = int(sel[0]) if sel else None
        self._update_period_action_buttons()

    def open_add_period_dialog(self):
        if not self.selected_chain_id:
            return
        chain = self.db.get_chain(self.selected_chain_id)
        periods = self.db.get_periods(self.selected_chain_id)

        def _on_save(payload):
            self.db.upsert_period(chain_id=self.selected_chain_id, **payload)
            self.refresh_all()
            return self.db.get_periods(self.selected_chain_id)

        PeriodDialog(self, chain=chain, periods=periods, on_save=_on_save)

    def open_edit_period_dialog(self):
        if not self.selected_chain_id or not self.selected_period_id:
            return
        chain = self.db.get_chain(self.selected_chain_id)
        periods = self.db.get_periods(self.selected_chain_id)
        target = next((p for p in periods if p["id"] == self.selected_period_id), None)
        if not target:
            return

        def _on_save(payload):
            self.db.upsert_period(chain_id=self.selected_chain_id, **payload)
            self.refresh_all()
            return self.db.get_periods(self.selected_chain_id)

        PeriodDialog(
            self, chain=chain, periods=periods, period_data=target, on_save=_on_save
        )

    def delete_selected_period(self):
        if not self.selected_period_id or not self.selected_chain_id:
            return
        if messagebox.askyesno(
            "Xác nhận xóa", "Bạn có chắc muốn xóa kỳ đóng hụi đang chọn?"
        ):
            self.db.delete_period(self.selected_period_id, self.selected_chain_id)
            self.selected_period_id = None
            self.refresh_all()

    # ================= MÔ PHỎNG DỰ TÍNH HỐT =================
    def _apply_bank_compare_visibility(self):
        show_bank = self.var_show_bank.get() == 1
        if show_bank:
            self.sim_cards_frame.grid_columnconfigure(2, weight=1, uniform="sim")
            self.sim_card_bank.grid(row=0, column=2, sticky="nsew", padx=4)
            self.tree_sim.configure(displaycolumns=self.sim_cols_all)
            self.tip_sim_table.set_text(
                "Nhấp vào bất kỳ dòng nào để xem chi tiết ở các ô phía trên.\n"
                "Cột 'So với NH' chỉ hiện cho các kỳ có lời (kỳ lỗ hiện '—').\n\n"
                "Màu sắc dòng:\n"
                "• Xám: Kỳ đã đóng (số liệu cố định)\n"
                "• Xanh đậm: Kỳ bạn đã hốt\n"
                "• Xanh nhạt (★): Hốt có lời (nhận > tổng đóng)\n"
                "• Đỏ nhạt: Hốt sớm (chưa có lời)"
            )
        else:
            self.sim_card_bank.grid_remove()
            self.sim_cards_frame.grid_columnconfigure(2, weight=0, uniform="")
            self.tree_sim.configure(displaycolumns=self.sim_cols_base)
            self.tip_sim_table.set_text(
                "Nhấp vào bất kỳ dòng nào để xem chi tiết ở 2 ô phía trên.\n\n"
                "Màu sắc dòng:\n"
                "• Xám: Kỳ đã đóng (số liệu cố định)\n"
                "• Xanh đậm: Kỳ bạn đã hốt\n"
                "• Xanh nhạt (★): Hốt có lời (nhận > tổng đóng)\n"
                "• Đỏ nhạt: Hốt sớm (chưa có lời)"
            )

    def _on_toggle_bank_compare(self):
        self._apply_bank_compare_visibility()
        self.run_simulation()

    def _on_sim_bid_change(self, *_args):
        if not self._sim_trace_paused:
            self.run_simulation()

    def _on_sim_row_selected(self, _event=None):
        sel = self.tree_sim.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("sim_"):
            k_str = iid.replace("sim_", "")
            if self.cmb_sim_period.get() != k_str:
                self.cmb_sim_period.set(k_str)
                self.run_simulation(rebuild_table=False)

    def run_simulation(self, rebuild_table: bool = True):
        if not self.selected_chain_id:
            return
        chain = self.db.get_chain(self.selected_chain_id)
        periods = self.db.get_periods(self.selected_chain_id)
        summary = summarize_chain_status(chain, periods)

        try:
            target_k = int(self.cmb_sim_period.get())
        except ValueError:
            target_k = 1

        exp_bid = parse_money(self.var_sim_bid.get())
        self.lbl_sim_fixed_badge.configure(
            text=f"Đã chốt {summary['periods_paid']} kỳ thực tế"
        )

        sim = simulate_pick_at_period(
            chain, periods, target_k, exp_bid, exp_bid, lock_past_bid=True
        )

        # Card 1: Tiền hốt nhận
        self.lbl_sim_c1_title.configure(text=f"Thực nhận ở Kỳ {target_k}")
        self.lbl_sim_net.configure(text=format_vnd(sim["net_received"]))
        self.lbl_sim_c1_sub1.configure(
            text=f"Thu hụi chết ({sim['dead_parts']}): {format_vnd(sim['dead_amount'])}"
        )
        self.lbl_sim_c1_sub2.configure(
            text=f"Thu hụi sống ({sim['living_parts']}): {format_vnd(sim['living_amount'])}"
        )
        bid_tag = "cố định từ lịch sử" if sim["is_fixed_period"] else "dự kiến"
        self.tip_sim_c1.set_text(
            f"Chi tiết tiền hốt Kỳ {target_k}:\n"
            f"• Hụi chết: {sim['dead_parts']} × {format_vnd(chain['denomination'])} = {format_vnd(sim['dead_amount'])}\n"
            f"• Hụi sống: {sim['living_parts']} × ({format_vnd(chain['denomination'])} - {format_vnd(sim['expected_bid'])} [{bid_tag}]) = {format_vnd(sim['living_amount'])}\n"
            f"• Không trừ thảo khi hốt (thảo {format_vnd(sim['commission'])} tính 1 lần đầu dây)."
        )

        N = int(chain["total_members"])
        cycle_type = chain.get("cycle_type", "Tháng")
        full_dur_str = format_cycle_duration(N, cycle_type)
        rem_dur_str = format_cycle_duration(sim["future_dead_periods"], cycle_type)

        # Card 2: Lời / Lỗ cuối dây + Lãi suất quy đổi theo năm
        self.lbl_sim_c2_title.configure(text=f"Lời / Lỗ (trọn {full_dur_str})")
        profit = sim["net_profit_hui"]
        p_sign = "+" if profit >= 0 else ""
        p_color = ("#15803D", "#4ADE80") if profit >= 0 else ("#B91C1C", "#F87171")
        self.lbl_sim_profit.configure(
            text=f"{p_sign}{format_vnd(profit)}", text_color=p_color
        )
        if profit > 0:
            self.lbl_sim_roi_badge.configure(
                text=f"~{sim['annual_roi_pct']:.2f}%/năm"
            )
            self.lbl_sim_roi_badge.pack(side="left", padx=(8, 0))
        else:
            self.lbl_sim_roi_badge.pack_forget()

        self.lbl_sim_c2_sub1.configure(
            text=f"Tổng đóng ({full_dur_str}): {format_vnd(sim['total_paid_all_chain'])}"
        )
        self.lbl_sim_c2_sub2.configure(
            text=(
                f"Đóng chết sau hốt ({sim['future_dead_periods']} kỳ): {format_vnd(sim['future_dead_payment'])}"
                if sim["future_dead_periods"] > 0
                else "Không còn kỳ đóng chết (kỳ chót)"
            )
        )
        roi_lines = (
            f"\n• Tỉ suất lời / tổng đóng: +{sim['roi_total_pct']:.2f}% (trọn {full_dur_str})"
            f"\n• Lãi suất quy đổi theo năm: ~{sim['annual_roi_pct']:.2f}%/năm"
            if profit > 0
            else ""
        )
        self.tip_sim_c2.set_text(
            f"Cách tính Lời / Lỗ trọn dây ({full_dur_str}):\n"
            f"• Đóng sống trước hốt ({sim['dead_parts']} kỳ): {format_vnd(sim['periods_paid_before_pick'])}\n"
            f"  (Thực tế {sim['actual_count_before']} kỳ: {format_vnd(sim['actual_paid_before'])} + Dự kiến {sim['estimated_count_before']} kỳ: {format_vnd(sim['estimated_paid_before'])})\n"
            f"• Đóng chết sau hốt ({sim['future_dead_periods']} kỳ): {format_vnd(sim['future_dead_payment'])}\n"
            f"• Tiền thảo 1 lần: {format_vnd(sim['commission'])}\n"
            f"• Tổng đóng: {format_vnd(sim['total_paid_all_chain'])}\n"
            f"• Lời/Lỗ = Thực nhận - Tổng đóng = {p_sign}{format_vnd(profit)}"
            f"{roi_lines}"
        )

        # Card 3: So với ngân hàng (tính trên cùng khung thời gian trọn dây N kỳ, chỉ hiện khi có lời)
        show_bank = self.var_show_bank.get() == 1
        bank_rate_num = float(chain.get("bank_interest_rate", 5.5))
        bank_rate_str = f"{bank_rate_num:.2f}".rstrip("0").rstrip(".")
        self.lbl_sim_c3_title.configure(text=f"So với NH (trọn {full_dur_str})")
        if show_bank:
            if profit > 0:
                vs_bank = sim["vs_bank_diff"]
                b_sign = "+" if vs_bank >= 0 else ""
                b_color = ("#15803D", "#4ADE80") if vs_bank >= 0 else ("#B91C1C", "#F87171")
                self.lbl_sim_vs_bank.configure(
                    text=f"{b_sign}{format_vnd(vs_bank)}", text_color=b_color
                )
                self.lbl_sim_bank_rate_badge.configure(
                    text=f"≈ {sim['equiv_bank_rate_pct']:.2f}%/năm"
                )
                self.lbl_sim_bank_rate_badge.pack(side="left", padx=(8, 0))

                if sim["future_dead_periods"] > 0:
                    self.lbl_sim_c3_sub1.configure(
                        text=f"Hụi + gửi tiền hốt {rem_dur_str}: {format_vnd(sim['effective_hui_gain_at_end'])}"
                    )
                    early_tip = (
                        f"• Hốt sớm ở Kỳ {target_k} ({format_vnd(sim['net_received'])}), "
                        f"đem gửi NH {bank_rate_str}%/năm trong {rem_dur_str} còn lại: +{format_vnd(sim['early_pot_interest_value'])}\n"
                    )
                else:
                    self.lbl_sim_c3_sub1.configure(
                        text=f"Tiền lời hụi ({full_dur_str}): {format_vnd(sim['effective_hui_gain_at_end'])}"
                    )
                    early_tip = ""

                self.lbl_sim_c3_sub2.configure(
                    text=f"Gửi góp NH ({full_dur_str}, {bank_rate_str}%): {format_vnd(sim['bank_interest_if_saved_to_end'])}"
                )
                self.tip_sim_c3.set_text(
                    f"Đối chiếu trên cùng thời gian trọn dây ({full_dur_str}):\n\n"
                    f"1) Chơi hụi (hốt Kỳ {target_k}):\n"
                    f"• Lời hụi trực tiếp: +{format_vnd(profit)}\n"
                    f"{early_tip}"
                    f"→ Tổng lợi ích hụi ({full_dur_str}): {format_vnd(sim['effective_hui_gain_at_end'])}\n"
                    f"   (Tương đương gửi góp NH ~{sim['equiv_bank_rate_pct']:.2f}%/năm)\n\n"
                    f"2) Gửi góp NH {bank_rate_str}%/năm ({full_dur_str}):\n"
                    f"• Đem đúng tiền đóng mỗi kỳ gửi NH đến Kỳ {N}: {format_vnd(sim['bank_interest_if_saved_to_end'])}\n\n"
                    f"⇒ Chênh lệch: {format_vnd(sim['effective_hui_gain_at_end'])} - "
                    f"{format_vnd(sim['bank_interest_if_saved_to_end'])} = {b_sign}{format_vnd(vs_bank)}"
                )
            else:
                self.lbl_sim_vs_bank.configure(
                    text="—", text_color=("gray50", "gray60")
                )
                self.lbl_sim_bank_rate_badge.pack_forget()
                self.lbl_sim_c3_sub1.configure(
                    text="Không so sánh (hốt cần tiền)"
                )
                self.lbl_sim_c3_sub2.configure(
                    text="Chỉ đối chiếu khi kỳ hốt có lời"
                )
                self.tip_sim_c3.set_text(
                    "Kỳ này chưa có lời (hốt sớm vì cần tiền) nên không đối chiếu với lãi gửi tiết kiệm ngân hàng."
                )

        if not rebuild_table:
            return

        for item in self.tree_sim.get_children():
            self.tree_sim.delete(item)

        recorded_other_picks = {
            int(p["period_number"])
            for p in periods
            if int(p["is_my_pick"]) == 0
        }
        my_picked_k = summary["picked_period_num"]

        first_profit_k = None
        best_profit_k = None
        best_profit_val = -1e18
        best_bank_k = None
        best_bank_val = -1e18

        for k in range(1, N + 1):
            s_k = simulate_pick_at_period(
                chain, periods, k, exp_bid, exp_bid, lock_past_bid=True
            )
            pf = s_k["net_profit_hui"]
            vb = s_k["vs_bank_diff"]

            if pf > 0:
                if first_profit_k is None:
                    first_profit_k = k
                if pf > best_profit_val:
                    best_profit_val = pf
                    best_profit_k = k
                if vb > best_bank_val:
                    best_bank_val = vb
                    best_bank_k = k

            if k == my_picked_k:
                k_label = f"Kỳ {k} (Đã hốt)"
                row_tag = "picked"
            elif k in recorded_other_picks:
                k_label = f"Kỳ {k} (Đã qua)"
                row_tag = "past"
            elif pf > 0:
                k_label = f"Kỳ {k} ★"
                row_tag = "profitable"
            else:
                k_label = f"Kỳ {k}"
                row_tag = "loss"

            net_cash_at_pick = s_k["net_received"] - s_k["paid_before_pick"]
            roi_yr_str = f"{s_k['annual_roi_pct']:.2f}%" if pf > 0 else "—"
            vs_bank_str = f"{'+' if vb >= 0 else ''}{format_vnd(vb)}" if pf > 0 else "—"

            self.tree_sim.insert(
                "",
                "end",
                iid=f"sim_{k}",
                tags=(row_tag,),
                values=(
                    k_label,
                    format_vnd(s_k["expected_bid"]),
                    format_vnd(s_k["net_received"]),
                    format_vnd(s_k["periods_paid_before_pick"]),
                    format_vnd(net_cash_at_pick),
                    format_vnd(s_k["total_paid_all_chain"]),
                    f"{'+' if pf >= 0 else ''}{format_vnd(pf)}",
                    roi_yr_str,
                    vs_bank_str,
                ),
            )

        parts = []
        if first_profit_k:
            parts.append(f"Có lời từ Kỳ {first_profit_k}")
        if show_bank and best_bank_k is not None:
            parts.append(
                f"Tối ưu so với NH: Kỳ {best_bank_k} ({'+' if best_bank_val >= 0 else ''}{format_vnd(best_bank_val)})"
            )
        elif best_profit_k is not None:
            parts.append(f"Lời cao nhất: Kỳ {best_profit_k} (+{format_vnd(best_profit_val)})")
        self.lbl_sim_insight.configure(
            text=("★ " + "  •  ".join(parts)) if parts else "Chưa có kỳ nào có lời ở mức thăm này"
        )

        if f"sim_{target_k}" in self.tree_sim.get_children():
            self.tree_sim.selection_set(f"sim_{target_k}")

    # ================= QUẢN LÝ DÂY HỤI =================
    def open_add_chain_dialog(self):
        def _on_save(data):
            new_id = self.db.add_chain(**data)
            self.selected_chain_id = new_id
            self.tabview.set("Lịch sử đóng")
            self.refresh_all()

        ChainDialog(self, "Thêm dây hụi mới", on_save=_on_save)

    def open_edit_chain_dialog(self):
        if not self.selected_chain_id:
            return
        chain = self.db.get_chain(self.selected_chain_id)

        def _on_save(data):
            self.db.update_chain(
                chain_id=self.selected_chain_id,
                status=chain["status"],
                **data,
            )
            self.refresh_all()

        ChainDialog(self, "Chỉnh sửa dây hụi", chain_data=chain, on_save=_on_save)

    def delete_selected_chain(self):
        if not self.selected_chain_id:
            return
        chain = self.db.get_chain(self.selected_chain_id)
        if messagebox.askyesno(
            "Xác nhận xóa dây hụi",
            f"Bạn có chắc muốn xóa dây '{chain['name']}' và toàn bộ lịch sử đóng?",
        ):
            self.db.delete_chain(self.selected_chain_id)
            self.selected_chain_id = None
            self.refresh_all()

    # ================= XUẤT EXCEL =================
    def export_excel_report(self):
        chains = self.db.get_all_chains()
        if not chains:
            messagebox.showwarning("Chưa có dữ liệu", "Chưa có dây hụi nào để xuất Excel!")
            return

        default_name = f"BaoCao_QuanLyHui_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
        project_dir = os.path.dirname(os.path.abspath(__file__))
        filepath = filedialog.asksaveasfilename(
            title="Lưu báo cáo Excel",
            initialdir=project_dir,
            initialfile=default_name,
            defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx")],
        )
        if not filepath:
            return

        periods_map = {c["id"]: self.db.get_periods(c["id"]) for c in chains}
        sel_chain = (
            self.db.get_chain(self.selected_chain_id)
            if self.selected_chain_id
            else chains[0]
        )
        sim_bid = parse_money(self.var_sim_bid.get())

        try:
            export_to_excel(filepath, chains, periods_map, sel_chain, sim_bid)
            messagebox.showinfo(
                "Xuất Excel thành công",
                f"Đã lưu báo cáo 3 sheet tại:\n{filepath}",
            )
        except Exception as e:
            messagebox.showerror("Lỗi xuất Excel", f"Không thể lưu file Excel:\n{e}")


if __name__ == "__main__":
    app = HuiApp()
    app.mainloop()
