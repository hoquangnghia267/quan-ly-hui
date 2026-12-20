import calendar
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

from calculator import format_vnd, calc_commission


def parse_money(val_str: str) -> float:
    """Chuyển chuỗi tiền VNĐ (hỗ trợ cả dấu chấm và dấu phẩy) thành số thực."""
    if not val_str:
        return 0.0
    cleaned = (
        str(val_str)
        .replace(",", "")
        .replace(".", "")
        .replace(" ", "")
        .replace("đ", "")
        .replace("VNĐ", "")
        .strip()
    )
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_percent(val_str: str) -> float:
    """Chuyển chuỗi phần trăm (hỗ trợ dấu chấm hoặc phẩy thập phân) thành số thực."""
    if not val_str:
        return 0.0
    cleaned = str(val_str).replace(",", ".").replace("%", "").replace(" ", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def calc_next_pay_date(chain: dict, periods: list, next_num: int) -> str:
    """Tính tự động ngày khui kỳ tiếp theo dựa vào kỳ gần nhất (hoặc ngày mở dây) và chu kỳ."""
    def _add_cycle(dt: datetime, cycle: str, steps: int = 1) -> datetime:
        if steps <= 0:
            return dt
        if cycle == "Tháng":
            month = dt.month - 1 + steps
            year = dt.year + month // 12
            month = month % 12 + 1
            day = min(dt.day, calendar.monthrange(year, month)[1])
            return dt.replace(year=year, month=month, day=day)
        if cycle == "15 ngày":
            return dt + timedelta(days=15 * steps)
        if cycle == "Tuần":
            return dt + timedelta(days=7 * steps)
        if cycle == "Ngày":
            return dt + timedelta(days=1 * steps)
        return dt

    cycle = chain.get("cycle_type", "Tháng")
    if periods:
        last_p = max(periods, key=lambda x: int(x["period_number"]))
        last_date_str = str(last_p.get("pay_date", "")).strip()
        try:
            last_dt = datetime.strptime(last_date_str, "%d/%m/%Y")
            steps = max(1, next_num - int(last_p["period_number"]))
            return _add_cycle(last_dt, cycle, steps).strftime("%d/%m/%Y")
        except ValueError:
            pass

    start_str = str(chain.get("start_date", "")).strip()
    try:
        start_dt = datetime.strptime(start_str, "%d/%m/%Y")
        return _add_cycle(start_dt, cycle, max(0, next_num - 1)).strftime("%d/%m/%Y")
    except ValueError:
        return datetime.now().strftime("%d/%m/%Y")


def fit_toplevel(win: ctk.CTkToplevel, parent, min_width: int, center: bool = True):
    """Tự động đo kích thước thực tế của nội dung (hỗ trợ mọi mức DPI) để không bao giờ bị cắt nút."""
    win.update_idletasks()
    try:
        scaling = float(win._get_window_scaling())
    except Exception:
        scaling = 1.0
    if scaling <= 0:
        scaling = 1.0

    req_w = int(win.winfo_reqwidth() / scaling)
    req_h = int(win.winfo_reqheight() / scaling)
    width = max(min_width, req_w + 12)
    height = req_h + 14

    if center:
        try:
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            phys_w = int(width * scaling)
            phys_h = int(height * scaling)
            x = max(20, px + (pw - phys_w) // 2)
            y = max(20, py + (ph - phys_h) // 2)
            win.geometry(f"{width}x{height}+{x}+{y}")
            return
        except Exception:
            pass
    win.geometry(f"{width}x{height}")


class InfoTip(ctk.CTkButton):
    """Biểu tượng dấu ? nhỏ gọn: di chuột hoặc bấm vào để xem giải thích chi tiết."""

    def __init__(self, master, text: str = "", size: int = 18, **kwargs):
        self._tip_text = text
        self._tip_window = None
        self._after_id = None
        self._pinned = False

        super().__init__(
            master,
            text="?",
            width=size,
            height=size,
            corner_radius=size // 2,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=("#E2E8F0", "#334155"),
            hover_color=("#2B7DE9", "#1F6AA5"),
            text_color=("#475569", "#CBD5E1"),
            border_width=0,
            command=self._toggle_pin,
            **kwargs,
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Destroy>", self._on_destroy)

    def set_text(self, text: str):
        self._tip_text = text
        if self._tip_window and self._tip_window.winfo_exists():
            self._hide_tip()

    def _on_enter(self, _event=None):
        self.configure(text_color="#FFFFFF")
        if not self._tip_text:
            return
        self._cancel_schedule()
        self._after_id = self.after(140, self._show_tip)

    def _on_leave(self, _event=None):
        self.configure(text_color=("#475569", "#CBD5E1"))
        self._cancel_schedule()
        if not self._pinned:
            self._hide_tip()
        else:
            # Nếu người dùng đã bấm giữ, tự ẩn nhẹ sau khi rời chuột một chút
            self._after_id = self.after(350, self._unpin_and_hide)

    def _toggle_pin(self):
        if not self._tip_text:
            return
        if self._tip_window and self._tip_window.winfo_exists() and self._pinned:
            self._pinned = False
            self._hide_tip()
        else:
            self._pinned = True
            self._show_tip()

    def _unpin_and_hide(self):
        self._pinned = False
        self._hide_tip()

    def _cancel_schedule(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show_tip(self):
        if not self._tip_text or not self.winfo_exists():
            return
        self._hide_tip()

        tw = tk.Toplevel(self)
        tw.wm_overrideredirect(True)
        try:
            tw.wm_attributes("-topmost", True)
        except Exception:
            pass
        tw.configure(bg="#475569")

        inner = tk.Frame(tw, bg="#1E293B", padx=11, pady=8)
        inner.pack(padx=1, pady=1)

        lbl = tk.Label(
            inner,
            text=self._tip_text,
            bg="#1E293B",
            fg="#F8FAFC",
            font=("Segoe UI", 9),
            justify="left",
            wraplength=320,
        )
        lbl.pack()

        tw.update_idletasks()
        tip_w = tw.winfo_reqwidth()
        tip_h = tw.winfo_reqheight()
        scr_w = self.winfo_screenwidth()
        scr_h = self.winfo_screenheight()

        x = self.winfo_rootx() + self.winfo_width() + 6
        y = self.winfo_rooty() - 4

        if x + tip_w > scr_w - 12:
            x = max(12, self.winfo_rootx() - tip_w - 6)
        if y + tip_h > scr_h - 16:
            y = max(12, scr_h - tip_h - 16)

        tw.wm_geometry(f"+{x}+{y}")
        self._tip_window = tw

    def _hide_tip(self):
        if self._tip_window is not None:
            try:
                if self._tip_window.winfo_exists():
                    self._tip_window.destroy()
            except Exception:
                pass
            self._tip_window = None

    def _on_destroy(self, _event=None):
        self._cancel_schedule()
        self._hide_tip()


def label_with_tip(
    parent,
    text: str,
    tip: str = "",
    font=None,
    text_color=None,
    pady=(0, 0),
    padx=(0, 0),
):
    """Tạo cặp Nhãn + icon ? nằm gọn trên 1 dòng, trả về (container_frame, label, info_tip)."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    lbl_kwargs = {"text": text}
    if font is not None:
        lbl_kwargs["font"] = font
    if text_color is not None:
        lbl_kwargs["text_color"] = text_color
    lbl = ctk.CTkLabel(row, **lbl_kwargs)
    lbl.pack(side="left")

    info = None
    if tip:
        info = InfoTip(row, text=tip, size=17)
        info.pack(side="left", padx=(5, 0))
    return row, lbl, info


class ChainDialog(ctk.CTkToplevel):
    """Cửa sổ Thêm mới / Chỉnh sửa Dây Hụi — tối giản 5 mục chính + phần Nâng cao thu gọn."""

    COMM_LABELS = {
        "VNĐ": "fixed",
        "% Mệnh giá": "percent_denom",
        "% Tổng hốt": "percent_pot",
    }
    COMM_KEYS = {v: k for k, v in COMM_LABELS.items()}

    def __init__(self, parent, title: str, chain_data=None, on_save=None):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.on_save = on_save
        self.chain_data = chain_data
        self._parent = parent
        self._adv_open = False

        self.transient(parent)
        self.grab_set()

        self._width = 500

        container = ctk.CTkFrame(self, corner_radius=12)
        container.pack(fill="both", expand=True, padx=16, pady=16)

        # Thanh nút hành động ghim cố định ở đáy trước để không bao giờ bị khuất
        self.btn_frame = ctk.CTkFrame(container, fg_color="transparent")
        self.btn_frame.pack(side="bottom", fill="x", padx=18, pady=(8, 14))

        ctk.CTkButton(
            self.btn_frame,
            text="Hủy",
            fg_color=("gray75", "gray35"),
            hover_color=("gray65", "gray28"),
            text_color=("#1E293B", "#F8FAFC"),
            width=95,
            height=38,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            self.btn_frame,
            text="Lưu dây hụi",
            fg_color="#1E8449",
            hover_color="#145A32",
            width=145,
            height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._save,
        ).pack(side="right")

        ctk.CTkLabel(
            container,
            text=title,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(anchor="w", padx=18, pady=(14, 10))

        form = ctk.CTkFrame(container, fg_color="transparent")
        form.pack(fill="x", padx=18)
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)

        # 1. Tên dây hụi
        ctk.CTkLabel(
            form, text="Tên dây hụi *", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 3))
        self.ent_name = ctk.CTkEntry(
            form, height=34, placeholder_text="VD: Hụi tháng 2 triệu - Chị Lan"
        )
        self.ent_name.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        # 2. Mệnh giá & Giá sàn (2 cột)
        r_denom, _, _ = label_with_tip(
            form,
            "Mệnh giá 1 phần *",
            "Số tiền gốc của 1 chân hụi mỗi kỳ (đơn vị VNĐ).",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        r_denom.grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(0, 3))

        r_min, _, _ = label_with_tip(
            form,
            "Giá sàn (VNĐ)",
            "Mức bỏ thăm thấp nhất của dây hụi (VD: dây 2tr sàn 210,000; dây 5tr sàn 710,000).\n"
            "Hệ thống sẽ tự động lấy giá sàn này khi dự tính hốt.",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        r_min.grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(0, 3))

        self.var_denom = tk.StringVar()
        self.ent_denom = ctk.CTkEntry(
            form, height=34, placeholder_text="VD: 2,000,000", textvariable=self.var_denom
        )
        self.ent_denom.grid(row=3, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))

        self.var_min_bid = tk.StringVar(value="")
        self.ent_min_bid = ctk.CTkEntry(
            form, height=34, placeholder_text="VD: 210,000", textvariable=self.var_min_bid
        )
        self.ent_min_bid.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        # 3. Số kỳ | Ngày mở | Chu kỳ (3 cột gọn gàng)
        row3 = ctk.CTkFrame(form, fg_color="transparent")
        row3.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        row3.grid_columnconfigure(0, weight=1)
        row3.grid_columnconfigure(1, weight=2)
        row3.grid_columnconfigure(2, weight=2)

        r_mem, _, _ = label_with_tip(
            row3,
            "Số kỳ *",
            "Tổng số phần (số kỳ khui) của cả dây hụi.",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        r_mem.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 3))
        ctk.CTkLabel(
            row3, text="Ngày mở dây", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=1, sticky="w", padx=(0, 8), pady=(0, 3))
        ctk.CTkLabel(
            row3, text="Chu kỳ khui", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=2, sticky="w", pady=(0, 3))

        self.ent_members = ctk.CTkEntry(row3, height=34, placeholder_text="VD: 12")
        self.ent_members.grid(row=1, column=0, sticky="ew", padx=(0, 8))

        self.ent_date = ctk.CTkEntry(row3, height=34, placeholder_text="DD/MM/YYYY")
        self.ent_date.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.ent_date.grid(row=1, column=1, sticky="ew", padx=(0, 8))

        self.cmb_cycle = ctk.CTkOptionMenu(
            row3, height=34, values=["Tháng", "15 ngày", "Tuần", "Ngày"]
        )
        self.cmb_cycle.set("Tháng")
        self.cmb_cycle.grid(row=1, column=2, sticky="ew")

        # 4. Tiền thảo (giá trị + đơn vị nằm ngang gọn gàng)
        r_comm, _, _ = label_with_tip(
            form,
            "Tiền thảo (đóng 1 lần Kỳ 1)",
            "Tiền hoa hồng cho chủ hụi, đóng 1 lần duy nhất ở Kỳ 1.\n"
            "• VNĐ: nhập số tiền cố định (VD: 1,000,000)\n"
            "• % Mệnh giá: % trên 1 phần mệnh giá\n"
            "• % Tổng hốt: % trên tổng dây hụi",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        r_comm.grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 3))

        comm_row = ctk.CTkFrame(form, fg_color="transparent")
        comm_row.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        comm_row.grid_columnconfigure(0, weight=1)

        self.ent_comm_val = ctk.CTkEntry(
            comm_row, height=34, placeholder_text="VD: 1,000,000 (0 nếu không có)"
        )
        self.ent_comm_val.insert(0, "1,000,000")
        self.ent_comm_val.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.cmb_comm_type = ctk.CTkOptionMenu(
            comm_row,
            height=34,
            width=125,
            values=list(self.COMM_LABELS.keys()),
        )
        self.cmb_comm_type.set("VNĐ")
        self.cmb_comm_type.grid(row=0, column=1, sticky="e")

        # 5. Phần Tùy chọn thêm (thu gọn mặc định: Lãi NH & Ghi chú)
        self.btn_adv_toggle = ctk.CTkButton(
            container,
            text="▸ Tùy chọn thêm (Ghi chú • Lãi NH: 5.5%)",
            anchor="w",
            height=30,
            fg_color="transparent",
            hover_color=("#E2E8F0", "#2B3544"),
            text_color=("#334155", "#CBD5E1"),
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._toggle_advanced,
        )
        self.btn_adv_toggle.pack(fill="x", padx=18, pady=(2, 4))

        self.adv_frame = ctk.CTkFrame(
            container, corner_radius=8, fg_color=("#F1F5F9", "#1E293B")
        )
        self.adv_frame.grid_columnconfigure(0, weight=2)
        self.adv_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            self.adv_frame, text="Ghi chú", font=ctk.CTkFont(size=12)
        ).grid(row=0, column=0, sticky="w", padx=(12, 6), pady=(10, 2))

        r_bank, _, _ = label_with_tip(
            self.adv_frame,
            "Lãi NH (%/năm)",
            "Lãi suất gửi tiết kiệm ngân hàng tham chiếu (chỉ dùng khi bạn bật so sánh ở tab Dự tính hốt).",
            font=ctk.CTkFont(size=12),
        )
        r_bank.grid(row=0, column=1, sticky="w", padx=(6, 12), pady=(10, 2))

        self.ent_note = ctk.CTkEntry(
            self.adv_frame, height=32, placeholder_text="Chủ hụi, ngày khui..."
        )
        self.ent_note.grid(row=1, column=0, sticky="ew", padx=(12, 6), pady=(0, 12))

        self.var_bank = tk.StringVar(value="5.5")
        self.ent_bank = ctk.CTkEntry(
            self.adv_frame, height=32, textvariable=self.var_bank
        )
        self.ent_bank.grid(row=1, column=1, sticky="ew", padx=(6, 12), pady=(0, 12))
        self.var_bank.trace_add("write", lambda *_: self._refresh_adv_label())

        # Populate if editing
        if chain_data:
            self.ent_name.insert(0, chain_data["name"])
            self.var_denom.set(f"{float(chain_data['denomination']):,.0f}")
            self.ent_members.insert(0, str(chain_data["total_members"]))
            min_v = float(chain_data.get("min_bid", 0.0))
            self.var_min_bid.set(f"{min_v:,.0f}" if min_v > 0 else "0")
            self.ent_date.delete(0, "end")
            self.ent_date.insert(0, chain_data["start_date"])
            self.cmb_cycle.set(chain_data.get("cycle_type", "Tháng"))
            c_type = chain_data.get("commission_type", "fixed")
            self.cmb_comm_type.set(self.COMM_KEYS.get(c_type, "VNĐ"))
            self.ent_comm_val.delete(0, "end")
            comm_v = float(chain_data["commission_value"])
            if c_type == "fixed":
                self.ent_comm_val.insert(0, f"{comm_v:,.0f}")
            else:
                self.ent_comm_val.insert(0, f"{comm_v:.2f}".rstrip("0").rstrip("."))
            bank_v = float(chain_data.get("bank_interest_rate", 5.5))
            self.var_bank.set(f"{bank_v:.2f}".rstrip("0").rstrip("."))
            self.ent_note.insert(0, chain_data.get("note", ""))

        self._refresh_adv_label()

        fit_toplevel(self, parent, min_width=self._width, center=True)
        self.ent_name.focus_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._save())

    def _refresh_adv_label(self):
        bank_r = self.var_bank.get().strip() or "5.5"
        arrow = "▾" if self._adv_open else "▸"
        self.btn_adv_toggle.configure(
            text=f"{arrow} Tùy chọn thêm (Ghi chú • Lãi NH: {bank_r}%)"
        )

    def _toggle_advanced(self):
        self._adv_open = not self._adv_open
        if self._adv_open:
            self.adv_frame.pack(fill="x", padx=18, pady=(0, 8), after=self.btn_adv_toggle)
        else:
            self.adv_frame.pack_forget()
        self._refresh_adv_label()
        fit_toplevel(self, self._parent, min_width=self._width, center=False)

    def _save(self):
        name = self.ent_name.get().strip()
        denom = parse_money(self.ent_denom.get())
        try:
            members = int(parse_money(self.ent_members.get()))
        except ValueError:
            members = 0
        min_bid = parse_money(self.var_min_bid.get())
        start_date = self.ent_date.get().strip() or datetime.now().strftime("%d/%m/%Y")
        cycle_type = self.cmb_cycle.get()
        comm_type = self.COMM_LABELS.get(self.cmb_comm_type.get(), "fixed")
        if comm_type == "fixed":
            comm_val = parse_money(self.ent_comm_val.get())
        else:
            comm_val = parse_percent(self.ent_comm_val.get())
        bank_rate = parse_percent(self.var_bank.get())
        note = self.ent_note.get().strip()

        if not name:
            messagebox.showwarning("Thiếu thông tin", "Vui lòng nhập tên dây hụi!", parent=self)
            return
        if denom <= 0:
            messagebox.showwarning("Không hợp lệ", "Mệnh giá hụi phải lớn hơn 0!", parent=self)
            return
        if members < 2:
            messagebox.showwarning("Không hợp lệ", "Tổng số kỳ phải từ 2 trở lên!", parent=self)
            return
        if min_bid < 0 or min_bid >= denom:
            messagebox.showwarning(
                "Không hợp lệ",
                "Thăm sàn phải >= 0 và nhỏ hơn mệnh giá!",
                parent=self,
            )
            return

        data = {
            "name": name,
            "denomination": denom,
            "total_members": members,
            "min_bid": min_bid,
            "start_date": start_date,
            "cycle_type": cycle_type,
            "commission_type": comm_type,
            "commission_value": comm_val,
            "bank_interest_rate": bank_rate if bank_rate >= 0 else 5.5,
            "note": note,
        }
        if self.on_save:
            self.on_save(data)
        self.destroy()


class PeriodDialog(ctk.CTkToplevel):
    """Cửa sổ Ghi nhận / Sửa kỳ đóng tiền — gọn, tự động tính tiền đóng, hỗ trợ nhập nhanh nhiều kỳ."""

    def __init__(
        self,
        parent,
        chain: dict,
        periods: list,
        period_data=None,
        on_save=None,
    ):
        super().__init__(parent)
        self.chain = chain
        self.periods = list(periods)
        self.period_data = period_data
        self.on_save = on_save
        self._suppress = False
        self._is_edit = period_data is not None

        self.M = float(chain["denomination"])
        self.N = int(chain["total_members"])
        self.min_bid = float(chain.get("min_bid", 0.0))
        self.commission_p1 = calc_commission(
            self.M,
            self.N,
            chain.get("commission_type", "fixed"),
            float(chain.get("commission_value", 0.0)),
        )

        self.title("Chỉnh sửa kỳ đóng" if self._is_edit else "Đóng tiền hụi")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        container = ctk.CTkFrame(self, corner_radius=12)
        container.pack(fill="both", expand=True, padx=16, pady=16)

        # Thanh nút hành động ghim cố định ở đáy trước để không bao giờ bị khuất
        btn_row = ctk.CTkFrame(container, fg_color="transparent")
        btn_row.pack(side="bottom", fill="x", padx=18, pady=(6, 14))

        ctk.CTkButton(
            btn_row,
            text="Hủy",
            width=82,
            height=38,
            fg_color=("gray75", "gray35"),
            hover_color=("gray65", "gray28"),
            text_color=("#1E293B", "#F8FAFC"),
            command=self.destroy,
        ).pack(side="left")

        self.btn_save_close = ctk.CTkButton(
            btn_row,
            text="Lưu",
            width=105,
            height=38,
            fg_color="#1E8449",
            hover_color="#145A32",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self._save(add_next=False),
        )
        self.btn_save_close.pack(side="right", padx=(8, 0))

        self.btn_save_next = ctk.CTkButton(
            btn_row,
            text="Lưu & Kỳ tiếp",
            width=125,
            height=38,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._save(add_next=True),
        )
        if not self._is_edit:
            self.btn_save_next.pack(side="right")

        # Header
        head_row = ctk.CTkFrame(container, fg_color="transparent")
        head_row.pack(fill="x", padx=18, pady=(14, 2))

        self.lbl_heading = ctk.CTkLabel(
            head_row,
            text="",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        self.lbl_heading.pack(side="left")

        self.lbl_status_badge = ctk.CTkLabel(
            head_row,
            text="Hụi sống",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=("#DBEAFE", "#1E3A5F"),
            text_color=("#1D4ED8", "#93C5FD"),
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.lbl_status_badge.pack(side="right")

        ctk.CTkLabel(
            container,
            text=f"{chain['name']}  •  Mệnh giá {format_vnd(self.M)}",
            font=ctk.CTkFont(size=12),
            text_color=("gray45", "gray65"),
        ).pack(anchor="w", padx=18, pady=(0, 10))

        form = ctk.CTkFrame(container, fg_color="transparent")
        form.pack(fill="x", padx=18)
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)

        # Row 0-1: Kỳ thứ | Ngày đóng
        ctk.CTkLabel(
            form, text="Kỳ thứ *", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 3))
        ctk.CTkLabel(
            form, text="Ngày đóng", font=ctk.CTkFont(size=12, weight="bold")
        ).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=(0, 3))

        self.var_p_num = tk.StringVar(value="1")
        self.ent_p_num = ctk.CTkEntry(form, height=34, textvariable=self.var_p_num)
        self.ent_p_num.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))
        self.var_p_num.trace_add("write", lambda *_: self._auto_calc())

        self.ent_p_date = ctk.CTkEntry(form, height=34, placeholder_text="DD/MM/YYYY")
        self.ent_p_date.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        # Row 2-3: Giá bỏ thăm
        r_bid, _, _ = label_with_tip(
            form,
            "Giá bỏ thăm (VNĐ)",
            (
                f"Mức bỏ thăm của người hốt kỳ này.\n"
                f"Thăm sàn của dây: {format_vnd(self.min_bid)}."
            ),
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        r_bid.grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 3))

        self.var_p_bid = tk.StringVar(value="0")
        self.ent_p_bid = ctk.CTkEntry(
            form, height=34, placeholder_text="VD: 200,000", textvariable=self.var_p_bid
        )
        self.ent_p_bid.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.var_p_bid.trace_add("write", lambda *_: self._auto_calc())

        # Row 4: Checkbox Mình hốt
        pick_row = ctk.CTkFrame(form, fg_color="transparent")
        pick_row.grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 10))

        self.var_is_my_pick = tk.IntVar(value=0)
        self.chk_my_pick = ctk.CTkCheckBox(
            pick_row,
            text="Kỳ này mình hốt hụi",
            variable=self.var_is_my_pick,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._auto_calc,
        )
        self.chk_my_pick.pack(side="left")
        InfoTip(
            pick_row,
            "Tích chọn nếu bạn là người hốt hụi kỳ này.\n"
            "• Kỳ hốt sẽ tự tính tiền hốt thực nhận.\n"
            "• Từ kỳ sau sẽ tự chuyển thành hụi chết (đóng nguyên mệnh giá).",
            size=17,
        ).pack(side="left", padx=(6, 0))

        # Row 5: Highlighted money box (tiền đóng hoặc tiền hốt nhận)
        self.money_box = ctk.CTkFrame(
            form, corner_radius=8, fg_color=("#EFF6FF", "#1E293B")
        )
        self.money_box.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        self.money_box.grid_columnconfigure(0, weight=1)

        money_head = ctk.CTkFrame(self.money_box, fg_color="transparent")
        money_head.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 3))

        self.lbl_money_title = ctk.CTkLabel(
            money_head,
            text="Tiền thực đóng (VNĐ)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#1E40AF", "#93C5FD"),
        )
        self.lbl_money_title.pack(side="left")

        self.tip_money_calc = InfoTip(money_head, text="", size=17)
        self.tip_money_calc.pack(side="left", padx=(6, 0))

        self.ent_p_paid = ctk.CTkEntry(
            self.money_box,
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.ent_p_received = ctk.CTkEntry(
            self.money_box,
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.ent_p_paid.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))

        self.lbl_warn_min = ctk.CTkLabel(
            self.money_box,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#D97706",
        )
        self.lbl_warn_min.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 6))

        # Row 6-7: Người hốt | Ghi chú (tùy chọn)
        ctk.CTkLabel(
            form, text="Người hốt (tùy chọn)", font=ctk.CTkFont(size=12)
        ).grid(row=6, column=0, sticky="w", padx=(0, 8), pady=(0, 3))
        ctk.CTkLabel(
            form, text="Ghi chú (tùy chọn)", font=ctk.CTkFont(size=12)
        ).grid(row=6, column=1, sticky="w", padx=(8, 0), pady=(0, 3))

        self.ent_p_winner = ctk.CTkEntry(form, height=32, placeholder_text="VD: Chị Lan")
        self.ent_p_winner.grid(row=7, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))

        self.ent_p_note = ctk.CTkEntry(form, height=32, placeholder_text="Ghi chú ngắn...")
        self.ent_p_note.grid(row=7, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        # Initialize values
        if self._is_edit:
            self._load_existing(period_data)
        else:
            self._load_next_period()

        fit_toplevel(self, parent, min_width=470, center=True)
        self.ent_p_bid.focus_set()
        self.ent_p_bid.select_range(0, "end")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._save(add_next=False))

    def _load_next_period(self):
        existing_nums = {int(p["period_number"]) for p in self.periods}
        next_num = 1
        while next_num in existing_nums and next_num < self.N:
            next_num += 1
        next_date = calc_next_pay_date(self.chain, self.periods, next_num)

        self._suppress = True
        self.var_p_num.set(str(next_num))
        self.ent_p_date.delete(0, "end")
        self.ent_p_date.insert(0, next_date)
        self.var_p_bid.set(f"{self.min_bid:,.0f}" if self.min_bid > 0 else "0")
        self.var_is_my_pick.set(0)
        self.ent_p_winner.delete(0, "end")
        self.ent_p_note.delete(0, "end")
        self._suppress = False

        self.lbl_heading.configure(text=f"Đóng tiền Kỳ {next_num}")
        if next_num >= self.N:
            self.btn_save_next.pack_forget()
        self._auto_calc()

    def _load_existing(self, target: dict):
        self._suppress = True
        self.var_p_num.set(str(target["period_number"]))
        self.ent_p_date.delete(0, "end")
        self.ent_p_date.insert(0, target["pay_date"])
        self.var_p_bid.set(f"{float(target['bid_amount']):,.0f}")
        self.var_is_my_pick.set(int(target["is_my_pick"]))
        self.ent_p_paid.delete(0, "end")
        self.ent_p_paid.insert(0, f"{float(target['amount_paid']):,.0f}")
        self.ent_p_received.delete(0, "end")
        self.ent_p_received.insert(0, f"{float(target['amount_received']):,.0f}")
        self.ent_p_winner.delete(0, "end")
        self.ent_p_winner.insert(0, target.get("winner_name", ""))
        self.ent_p_note.delete(0, "end")
        self.ent_p_note.insert(0, target.get("note", ""))
        self._suppress = False

        self.lbl_heading.configure(text=f"Chỉnh sửa Kỳ {target['period_number']}")
        self._sync_money_box_mode(
            is_my_pick=int(target["is_my_pick"]) == 1,
            status_text=target["my_status"],
            tip_text="Bạn có thể sửa trực tiếp số tiền hoặc thay đổi Giá bỏ thăm để tự tính lại.",
            warn_text="",
        )

    def _sync_money_box_mode(
        self, is_my_pick: bool, status_text: str, tip_text: str, warn_text: str
    ):
        self._current_status = status_text
        self.tip_money_calc.set_text(tip_text)
        self.lbl_warn_min.configure(text=warn_text)

        if is_my_pick:
            self.lbl_status_badge.configure(
                text="Mình hốt",
                fg_color=("#DCFCE7", "#14532D"),
                text_color=("#15803D", "#86EFAC"),
            )
            self.money_box.configure(fg_color=("#ECFDF5", "#142E24"))
            self.lbl_money_title.configure(
                text="Tiền hốt thực nhận (VNĐ)",
                text_color=("#15803D", "#86EFAC"),
            )
            self.ent_p_paid.grid_forget()
            self.ent_p_received.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))
        else:
            if status_text == "Hụi chết":
                self.lbl_status_badge.configure(
                    text="Hụi chết",
                    fg_color=("#FEE2E2", "#451A1A"),
                    text_color=("#B91C1C", "#FCA5A5"),
                )
            else:
                self.lbl_status_badge.configure(
                    text="Hụi sống",
                    fg_color=("#DBEAFE", "#1E3A5F"),
                    text_color=("#1D4ED8", "#93C5FD"),
                )
            self.money_box.configure(fg_color=("#EFF6FF", "#1E293B"))
            self.lbl_money_title.configure(
                text="Tiền thực đóng (VNĐ)",
                text_color=("#1E40AF", "#93C5FD"),
            )
            self.ent_p_received.grid_forget()
            self.ent_p_paid.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 6))

    def _auto_calc(self):
        if self._suppress:
            return
        try:
            p_num = int(parse_money(self.var_p_num.get()))
        except ValueError:
            p_num = 1
        if p_num < 1:
            p_num = 1

        if not self._is_edit:
            self.lbl_heading.configure(text=f"Đóng tiền Kỳ {p_num}")

        bid = parse_money(self.var_p_bid.get())
        is_my_pick = self.var_is_my_pick.get() == 1
        picked_before = any(
            int(p["is_my_pick"]) == 1 and int(p["period_number"]) < p_num
            for p in self.periods
        )

        warn_text = (
            f"Lưu ý: Thấp hơn thăm sàn ({format_vnd(self.min_bid)})"
            if (self.min_bid > 0 and bid < self.min_bid and not picked_before)
            else ""
        )

        if is_my_pick:
            dead_amt = (p_num - 1) * self.M
            living_amt = (self.N - p_num) * max(0.0, self.M - bid)
            gross = dead_amt + living_amt
            if p_num == 1:
                net_rec = gross - self.commission_p1
                tip = (
                    f"Hốt Kỳ 1:\n"
                    f"• Tổng thu: {format_vnd(gross)}\n"
                    f"• Trừ thảo Kỳ 1: -{format_vnd(self.commission_p1)}\n"
                    f"= Thực nhận: {format_vnd(net_rec)}"
                )
            else:
                net_rec = gross
                tip = (
                    f"Hốt Kỳ {p_num}:\n"
                    f"• Thu hụi chết ({p_num - 1}): {format_vnd(dead_amt)}\n"
                    f"• Thu hụi sống ({self.N - p_num}): {format_vnd(living_amt)}\n"
                    f"• Không trừ thảo (đã tính ở Kỳ 1)\n"
                    f"= Thực nhận: {format_vnd(net_rec)}"
                )

            self.ent_p_paid.delete(0, "end")
            self.ent_p_paid.insert(0, "0")
            self.ent_p_received.delete(0, "end")
            self.ent_p_received.insert(0, f"{net_rec:,.0f}")
            if not self.ent_p_winner.get().strip():
                self.ent_p_winner.insert(0, "Mình hốt")

            self._sync_money_box_mode(True, "Mình hốt", tip, warn_text)
        elif picked_before:
            if self.ent_p_winner.get().strip() in ("Mình hốt", "Bản thân (Mình hốt)"):
                self.ent_p_winner.delete(0, "end")
            self.ent_p_paid.delete(0, "end")
            self.ent_p_paid.insert(0, f"{self.M:,.0f}")
            self.ent_p_received.delete(0, "end")
            self.ent_p_received.insert(0, "0")
            tip = f"Bạn đã hốt ở kỳ trước nên kỳ này đóng hụi chết nguyên mệnh giá ({format_vnd(self.M)})."
            self._sync_money_box_mode(False, "Hụi chết", tip, "")
        else:
            if self.ent_p_winner.get().strip() in ("Mình hốt", "Bản thân (Mình hốt)"):
                self.ent_p_winner.delete(0, "end")
            living_pay = max(0.0, self.M - bid)
            self.ent_p_paid.delete(0, "end")
            self.ent_p_paid.insert(0, f"{living_pay:,.0f}")
            self.ent_p_received.delete(0, "end")
            self.ent_p_received.insert(0, "0")
            if p_num == 1 and self.commission_p1 > 0:
                tip = (
                    f"Công thức: Mệnh giá {format_vnd(self.M)} - Thăm {format_vnd(bid)} = {format_vnd(living_pay)}.\n"
                    f"Tiền thảo đầu kỳ ({format_vnd(self.commission_p1)}) sẽ được cộng tự động vào Tổng đã đóng."
                )
            else:
                tip = (
                    f"Công thức: Mệnh giá {format_vnd(self.M)} - Thăm {format_vnd(bid)} = {format_vnd(living_pay)}.\n"
                    f"Không phát sinh tiền thảo."
                )
            self._sync_money_box_mode(False, "Hụi sống", tip, warn_text)

    def _save(self, add_next: bool = False):
        try:
            p_num = int(parse_money(self.var_p_num.get()))
        except ValueError:
            p_num = 0

        if p_num < 1 or p_num > self.N:
            messagebox.showwarning(
                "Kỳ không hợp lệ",
                f"Kỳ thứ phải nằm trong khoảng từ 1 đến {self.N}!",
                parent=self,
            )
            return

        bid = parse_money(self.var_p_bid.get())
        my_status = getattr(self, "_current_status", "Hụi sống")

        if self.min_bid > 0 and bid < self.min_bid and my_status != "Hụi chết":
            use_min = messagebox.askyesno(
                "Thấp hơn thăm sàn",
                f"Giá thăm đang nhập ({format_vnd(bid)}) thấp hơn mức sàn ({format_vnd(self.min_bid)}).\n\n"
                f"Bạn có muốn tự động lấy mức sàn {format_vnd(self.min_bid)} không?",
                parent=self,
            )
            if use_min:
                self.var_p_bid.set(f"{self.min_bid:,.0f}")
                self._auto_calc()
                bid = self.min_bid

        pay_date = self.ent_p_date.get().strip() or datetime.now().strftime("%d/%m/%Y")
        is_my_pick = int(self.var_is_my_pick.get())
        my_status = getattr(self, "_current_status", "Hụi sống")
        paid = parse_money(self.ent_p_paid.get())
        received = parse_money(self.ent_p_received.get())
        winner = self.ent_p_winner.get().strip()
        note = self.ent_p_note.get().strip()

        payload = {
            "period_number": p_num,
            "pay_date": pay_date,
            "bid_amount": bid,
            "is_my_pick": is_my_pick,
            "my_status": my_status,
            "amount_paid": paid,
            "amount_received": received,
            "winner_name": winner,
            "note": note,
        }

        if self.on_save:
            updated_periods = self.on_save(payload)
            if updated_periods is not None:
                self.periods = list(updated_periods)

        if add_next and p_num < self.N:
            self._is_edit = False
            self._load_next_period()
            self.ent_p_bid.focus_set()
            self.ent_p_bid.select_range(0, "end")
        else:
            self.destroy()
