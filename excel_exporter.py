from typing import List, Dict, Any, Optional
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from calculator import simulate_pick_at_period, summarize_chain_status


COMMISSION_LABELS = {
    "fixed": "Cố định (VNĐ) - Đóng ở Kỳ 1",
    "percent_denom": "% Mệnh giá 1 phần - Đóng ở Kỳ 1",
    "percent_pot": "% Tổng hốt - Đóng ở Kỳ 1",
}


def export_to_excel(
    filepath: str,
    all_chains: List[Dict[str, Any]],
    periods_by_chain: Dict[int, List[Dict[str, Any]]],
    selected_chain: Optional[Dict[str, Any]] = None,
    sim_bid: float = 0.0,
):
    wb = openpyxl.Workbook()

    title_font = Font(name="Segoe UI", size=14, bold=True, color="1F4E79")
    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    sub_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    bold_font = Font(name="Segoe UI", size=10, bold=True)
    normal_font = Font(name="Segoe UI", size=10)
    thin_border = Border(
        left=Side(style="thin", color="BFBFBF"),
        right=Side(style="thin", color="BFBFBF"),
        top=Side(style="thin", color="BFBFBF"),
        bottom=Side(style="thin", color="BFBFBF"),
    )
    money_fmt = "#,##0"

    # --- SHEET 1: TỔNG QUAN DÒNG TIỀN HỤI ---
    ws1 = wb.active
    ws1.title = "Tong_Quan_Day_Hui"

    ws1["A1"] = "BÁO CÁO TỔNG QUAN QUẢN LÝ DÒNG TIỀN HỤI"
    ws1["A1"].font = title_font

    headers1 = [
        "ID",
        "Tên Dây Hụi",
        "Mệnh Giá (VNĐ)",
        "Tổng Số Kỳ",
        "Thăm Thấp Nhất (VNĐ)",
        "Ngày Mở",
        "Chu Kỳ",
        "Số Kỳ Đã Đóng",
        "Tiền Đóng Các Kỳ (Chưa Thảo)",
        "Tiền Thảo Đầu Kỳ (1 Lần)",
        "Tổng Đã Đóng (Đã Gồm Thảo)",
        "Tổng Tiền Đã Hốt (VNĐ)",
        "Dự Kiến Còn Phải Đóng (VNĐ)",
        "Trạng Thái",
        "Ghi Chú",
    ]

    for col_idx, h in enumerate(headers1, start=1):
        cell = ws1.cell(row=3, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    total_periods_only = 0.0
    total_comm_paid = 0.0
    total_all_paid = 0.0
    total_all_received = 0.0
    total_all_remain = 0.0

    for row_idx, ch in enumerate(all_chains, start=4):
        c_periods = periods_by_chain.get(ch["id"], [])
        summary = summarize_chain_status(ch, c_periods)
        total_periods_only += summary["periods_paid_only"]
        total_comm_paid += summary["commission_paid"]
        total_all_paid += summary["total_paid_so_far"]
        total_all_received += summary["total_received_so_far"]
        total_all_remain += summary["remaining_payable_est"]

        row_vals = [
            ch["id"],
            ch["name"],
            float(ch["denomination"]),
            int(ch["total_members"]),
            float(ch.get("min_bid", 0.0)),
            ch["start_date"],
            ch["cycle_type"],
            f"{summary['periods_paid']}/{ch['total_members']}",
            summary["periods_paid_only"],
            summary["commission_paid"],
            summary["total_paid_so_far"],
            summary["total_received_so_far"],
            summary["remaining_payable_est"],
            ch["status"],
            ch.get("note", ""),
        ]
        for col_idx, val in enumerate(row_vals, start=1):
            c = ws1.cell(row=row_idx, column=col_idx, value=val)
            c.font = normal_font
            c.border = thin_border
            if col_idx in (3, 5, 9, 10, 11, 12, 13):
                c.number_format = money_fmt

    sum_row = len(all_chains) + 4
    ws1.cell(row=sum_row, column=2, value="TỔNG CỘNG").font = bold_font
    for col_idx, total_val in (
        (9, total_periods_only),
        (10, total_comm_paid),
        (11, total_all_paid),
        (12, total_all_received),
        (13, total_all_remain),
    ):
        c_tot = ws1.cell(row=sum_row, column=col_idx, value=total_val)
        c_tot.font = bold_font
        c_tot.number_format = money_fmt
        c_tot.fill = sub_fill
        c_tot.border = thin_border

    # --- SHEET 2: LỊCH SỬ ĐÓNG TIỀN TỪNG KỲ ---
    ws2 = wb.create_sheet(title="Lich_Su_Dong_Tien")
    ws2["A1"] = "CHI TIẾT LỊCH SỬ ĐÓNG HỤI TỪNG KỲ (CỘT LŨY KẾ ĐÃ CỘNG TIỀN THẢO ĐẦU KỲ)"
    ws2["A1"].font = title_font

    headers2 = [
        "Tên Dây Hụi",
        "Kỳ Thứ",
        "Ngày Đóng",
        "Trạng Thái Chân",
        "Giá Bỏ Thăm (VNĐ)",
        "Thực Đóng Kỳ (Chưa Thảo)",
        "Lũy Kế Đã Đóng (Đã Gồm Thảo)",
        "Số Tiền Thực Nhận Hốt (VNĐ)",
        "Người Hốt",
        "Ghi Chú",
    ]
    for col_idx, h in enumerate(headers2, start=1):
        cell = ws2.cell(row=3, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    curr_row = 4
    for ch in all_chains:
        c_periods = periods_by_chain.get(ch["id"], [])
        summary = summarize_chain_status(ch, c_periods)
        cumulative = float(summary["commission_paid"])
        for p in c_periods:
            cumulative += float(p["amount_paid"])
            vals = [
                ch["name"],
                int(p["period_number"]),
                p["pay_date"],
                p["my_status"],
                float(p["bid_amount"]),
                float(p["amount_paid"]),
                cumulative,
                float(p["amount_received"]),
                p.get("winner_name", ""),
                p.get("note", ""),
            ]
            for col_idx, val in enumerate(vals, start=1):
                c = ws2.cell(row=curr_row, column=col_idx, value=val)
                c.font = normal_font
                c.border = thin_border
                if col_idx in (5, 6, 7, 8):
                    c.number_format = money_fmt
            curr_row += 1

    # --- SHEET 3: BẢNG MÔ PHỎNG HỐT HỤI THEO KỲ ---
    target_ch = selected_chain or (all_chains[0] if all_chains else None)
    if target_ch:
        ws3 = wb.create_sheet(title="Mo_Phong_Hot_Hui")
        c_periods = periods_by_chain.get(target_ch["id"], [])
        min_b = float(target_ch.get("min_bid", 0.0))
        default_bid = max(min_b, sim_bid if sim_bid > 0 else min_b)

        ws3["A1"] = f"BẢNG MÔ PHỎNG HỐT HỤI - {target_ch['name'].upper()}"
        ws3["A1"].font = title_font
        ws3["A2"] = (
            f"Mệnh giá: {float(target_ch['denomination']):,.0f} đ | "
            f"Tổng số phần: {target_ch['total_members']} | "
            f"Giá sàn: {min_b:,.0f} đ | "
            f"Giá thăm dự kiến các kỳ còn lại: {default_bid:,.0f} đ"
        )
        ws3["A2"].font = bold_font

        headers3 = [
            "Kỳ Hốt",
            "Loại Dữ Liệu",
            "Giá Thăm Áp Dụng (VNĐ)",
            "Thực Nhận Về Tay (VNĐ)",
            "Đã Đóng Trước Hốt (VNĐ)",
            "Thực Dư Lúc Hốt (VNĐ)",
            "Tổng Đóng Cả Dây (Gồm Thảo) (VNĐ)",
            "Lời / Lỗ Cuối Dây (VNĐ)",
            "So Với Gửi Ngân Hàng (VNĐ)",
        ]
        for col_idx, h in enumerate(headers3, start=1):
            cell = ws3.cell(row=4, column=col_idx, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = thin_border

        N = int(target_ch["total_members"])
        for k in range(1, N + 1):
            sim = simulate_pick_at_period(
                target_ch, c_periods, k, default_bid, default_bid, lock_past_bid=True
            )
            net_cash_at_pick = sim["net_received"] - sim["paid_before_pick"]
            row_vals = [
                f"Kỳ {k}",
                "Cố định (Đã qua)" if sim["is_fixed_period"] else "Dự kiến",
                sim["expected_bid"],
                sim["net_received"],
                sim["periods_paid_before_pick"],
                net_cash_at_pick,
                sim["total_paid_all_chain"],
                sim["net_profit_hui"],
                sim["vs_bank_diff"],
            ]
            r_idx = 4 + k
            for col_idx, val in enumerate(row_vals, start=1):
                c = ws3.cell(row=r_idx, column=col_idx, value=val)
                c.font = normal_font
                c.border = thin_border
                if col_idx >= 3:
                    c.number_format = money_fmt

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                if cell.row in (1, 2):
                    continue
                val_str = str(cell.value or "")
                max_len = max(max_len, len(val_str))
            ws.column_dimensions[col_letter].width = max(max_len + 5, 14)

    wb.save(filepath)
