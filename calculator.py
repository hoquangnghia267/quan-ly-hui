from typing import Dict, List, Any


def format_vnd(amount: float) -> str:
    """Định dạng số tiền VNĐ dễ đọc (ví dụ: 5,000,000 đ)."""
    if amount is None:
        return "0 đ"
    sign = "-" if amount < 0 else ""
    return f"{sign}{abs(round(amount)):,} đ"


def calc_commission(
    denomination: float,
    total_members: int,
    commission_type: str,
    commission_value: float,
) -> float:
    """
    Tính tiền thảo (hoa hồng cho chủ hụi - chỉ đóng 1 lần duy nhất vào đầu dây):
    - 'fixed': Số tiền cố định (VNĐ)
    - 'percent_denom': % trên 1 phần mệnh giá hụi
    - 'percent_pot': % trên tổng mệnh giá dây hụi ((total_members - 1) * denomination)
    """
    if commission_type == "percent_denom":
        return denomination * (commission_value / 100.0)
    elif commission_type == "percent_pot":
        return (total_members - 1) * denomination * (commission_value / 100.0)
    else:
        return commission_value


def get_cycles_per_year(cycle_type: str) -> float:
    """Quy đổi chu kỳ khui hụi ra số kỳ trong 1 năm để tính lãi ngân hàng tương ứng."""
    mapping = {
        "Tháng": 12.0,
        "15 ngày": 24.0,
        "Tuần": 52.0,
        "Ngày": 365.0,
    }
    return mapping.get(cycle_type, 12.0)


def format_cycle_duration(count: int, cycle_type: str) -> str:
    """Hiển thị khoảng thời gian theo đúng chu kỳ của dây (VD: '16 tháng', '6 tháng', '10 tuần')."""
    unit_map = {
        "Tháng": "tháng",
        "15 ngày": "kỳ (15 ngày)",
        "Tuần": "tuần",
        "Ngày": "ngày",
    }
    unit = unit_map.get(cycle_type, "kỳ")
    return f"{count} {unit}"


def simulate_pick_at_period(
    chain: Dict[str, Any],
    periods: List[Dict[str, Any]],
    target_period: int,
    expected_bid: float,
    assumed_other_bid: float = None,
    lock_past_bid: bool = False,
) -> Dict[str, Any]:
    """
    Dự tính chi tiết nếu hốt hụi ở kỳ `target_period` (1 <= target_period <= total_members).
    - Nếu `lock_past_bid=True` và kỳ `target_period` đã có trong lịch sử đóng (Tab 1),
      sẽ lấy cố định `bid_amount` thực tế đã nhập ở Tab 1 cho kỳ đó.
    - Toàn bộ số tiền đã đóng ở các kỳ trước `target_period` (từ kỳ 1 đến target_period - 1)
      nếu đã nhập ở Tab 1 sẽ được giữ CỐ ĐỊNH 100% theo dữ liệu thực tế.
    """
    M = float(chain["denomination"])
    N = int(chain["total_members"])
    min_bid = float(chain.get("min_bid", 0.0))

    target_period = max(1, min(N, int(target_period)))
    recorded_map = {int(p["period_number"]): p for p in periods}

    is_fixed_period = False
    if lock_past_bid and target_period in recorded_map and float(recorded_map[target_period]["bid_amount"]) > 0:
        effective_bid = float(recorded_map[target_period]["bid_amount"])
        is_fixed_period = True
    else:
        effective_bid = max(min_bid, min(M, float(expected_bid)))

    commission_once = calc_commission(
        M,
        N,
        chain.get("commission_type", "fixed"),
        float(chain.get("commission_value", 0.0)),
    )

    if assumed_other_bid is None:
        assumed_other_bid = effective_bid
    else:
        assumed_other_bid = max(min_bid, float(assumed_other_bid))

    dead_parts = target_period - 1
    living_parts = N - target_period

    dead_amount = dead_parts * M
    living_unit = max(0.0, M - effective_bid)
    living_amount = living_parts * living_unit
    gross_pot = dead_amount + living_amount
    net_received = gross_pot

    # 1. Tiền đóng ở (k - 1) kỳ sống trước khi hốt (kỳ 1 .. target_period - 1)
    # Các kỳ đã nhập ở Tab 1 được lấy CỐ ĐỊNH theo số tiền thực đóng
    periods_paid_before_pick = 0.0
    actual_paid_before = 0.0
    actual_count_before = 0
    estimated_paid_before = 0.0
    estimated_count_before = 0
    cashflows_before_pick = [(1, commission_once)]

    for k in range(1, target_period):
        if k in recorded_map and int(recorded_map[k]["is_my_pick"]) == 0:
            amt = float(recorded_map[k]["amount_paid"])
            actual_paid_before += amt
            actual_count_before += 1
        else:
            amt = max(0.0, M - assumed_other_bid)
            estimated_paid_before += amt
            estimated_count_before += 1
        periods_paid_before_pick += amt
        cashflows_before_pick.append((k, amt))

    interest_gained_before = (dead_parts * M) - periods_paid_before_pick
    interest_paid_to_living = living_parts * effective_bid
    paid_before_pick_with_comm = periods_paid_before_pick + commission_once

    # 2. Số tiền phải đóng hụi chết sau khi hốt (kỳ target_period + 1 .. N)
    future_dead_periods = N - target_period
    future_dead_payment = future_dead_periods * M

    # 3. Tổng tiền đóng cả dây (Bao gồm: Đóng sống trước hốt + Đóng chết sau hốt + Thảo 1 lần)
    total_paid_without_comm = periods_paid_before_pick + future_dead_payment
    total_paid_all_chain = total_paid_without_comm + commission_once

    # 4. Lời / Lỗ cuối dây
    net_profit_hui = net_received - total_paid_all_chain

    # --- Tỉ suất lời & So sánh với gửi tiết kiệm ngân hàng (tính trên trọn dây N kỳ) ---
    annual_rate = float(chain.get("bank_interest_rate", 5.5)) / 100.0
    cycles_per_year = get_cycles_per_year(chain.get("cycle_type", "Tháng"))
    rate_per_cycle = annual_rate / cycles_per_year
    duration_years = N / cycles_per_year if cycles_per_year > 0 else 1.0

    roi_total_pct = (
        (net_profit_hui / total_paid_all_chain) * 100.0
        if total_paid_all_chain > 0
        else 0.0
    )
    annual_roi_pct = roi_total_pct / duration_years if duration_years > 0 else 0.0

    bank_interest_until_pick = 0.0
    for k, amt in cashflows_before_pick:
        periods_held = max(0, target_period - k)
        bank_interest_until_pick += amt * rate_per_cycle * periods_held

    weighted_capital_cycles = 0.0
    for k, amt in cashflows_before_pick:
        weighted_capital_cycles += amt * (N - k)
    for k in range(target_period + 1, N + 1):
        weighted_capital_cycles += M * (N - k)

    weighted_capital_years = (
        weighted_capital_cycles / cycles_per_year if cycles_per_year > 0 else 0.0
    )
    bank_interest_if_saved_to_end = weighted_capital_cycles * rate_per_cycle

    early_pot_interest_value = net_received * rate_per_cycle * (N - target_period)
    effective_hui_gain_at_end = net_profit_hui + early_pot_interest_value
    vs_bank_diff = effective_hui_gain_at_end - bank_interest_if_saved_to_end
    equiv_bank_rate_pct = (
        (effective_hui_gain_at_end / weighted_capital_years) * 100.0
        if weighted_capital_years > 0
        else 0.0
    )

    return {
        "target_period": target_period,
        "total_members": N,
        "expected_bid": effective_bid,
        "is_fixed_period": is_fixed_period,
        "min_bid": min_bid,
        "assumed_other_bid": assumed_other_bid,
        "dead_parts": dead_parts,
        "living_parts": living_parts,
        "dead_amount": dead_amount,
        "living_unit": living_unit,
        "living_amount": living_amount,
        "gross_pot": gross_pot,
        "commission": commission_once,
        "net_received": net_received,
        "actual_paid_before": actual_paid_before,
        "actual_count_before": actual_count_before,
        "estimated_paid_before": estimated_paid_before,
        "estimated_count_before": estimated_count_before,
        "periods_paid_before_pick": periods_paid_before_pick,
        "paid_before_pick": paid_before_pick_with_comm,
        "future_dead_periods": future_dead_periods,
        "future_dead_payment": future_dead_payment,
        "total_paid_without_comm": total_paid_without_comm,
        "total_paid_all_chain": total_paid_all_chain,
        "interest_gained_before": interest_gained_before,
        "interest_paid_to_living": interest_paid_to_living,
        "net_profit_hui": net_profit_hui,
        "duration_years": duration_years,
        "roi_total_pct": roi_total_pct,
        "annual_roi_pct": annual_roi_pct,
        "bank_interest_until_pick": bank_interest_until_pick,
        "bank_interest_if_saved_to_end": bank_interest_if_saved_to_end,
        "early_pot_interest_value": early_pot_interest_value,
        "effective_hui_gain_at_end": effective_hui_gain_at_end,
        "vs_bank_diff": vs_bank_diff,
        "equiv_bank_rate_pct": equiv_bank_rate_pct,
    }


def summarize_chain_status(
    chain: Dict[str, Any], periods: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Tổng hợp thống kê hiện tại của 1 dây hụi."""
    M = float(chain["denomination"])
    N = int(chain["total_members"])
    min_bid = float(chain.get("min_bid", 0.0))
    periods_paid = len(periods)

    commission_once = calc_commission(
        M,
        N,
        chain.get("commission_type", "fixed"),
        float(chain.get("commission_value", 0.0)),
    )

    periods_paid_only = sum(float(p["amount_paid"]) for p in periods)
    commission_paid = commission_once if periods_paid > 0 else 0.0
    total_paid_with_comm = periods_paid_only + commission_paid

    total_received_so_far = sum(float(p["amount_received"]) for p in periods)
    living_periods = [p for p in periods if int(p["is_my_pick"]) == 0]
    avg_bid = (
        sum(float(p["bid_amount"]) for p in living_periods) / len(living_periods)
        if living_periods
        else min_bid
    )

    my_pick_period = next((p for p in periods if int(p["is_my_pick"]) == 1), None)
    remaining_periods = max(0, N - periods_paid)

    if my_pick_period:
        remaining_payable_est = remaining_periods * M
    else:
        effective_avg_bid = max(min_bid, avg_bid)
        est_living_pay = max(0.0, M - effective_avg_bid)
        payable_cycles_left = max(0, remaining_periods - 1)
        remaining_payable_est = payable_cycles_left * est_living_pay
        if periods_paid == 0 and remaining_periods > 0:
            remaining_payable_est += commission_once

    return {
        "denomination": M,
        "total_members": N,
        "min_bid": min_bid,
        "commission_period_1": commission_once,
        "commission_paid": commission_paid,
        "periods_paid": periods_paid,
        "remaining_periods": remaining_periods,
        "periods_paid_only": periods_paid_only,
        "total_paid_so_far": total_paid_with_comm,
        "total_received_so_far": total_received_so_far,
        "avg_bid": avg_bid,
        "has_picked": my_pick_period is not None,
        "picked_period_num": int(my_pick_period["period_number"]) if my_pick_period else 0,
        "picked_bid_val": float(my_pick_period["bid_amount"]) if my_pick_period else min_bid,
        "remaining_payable_est": remaining_payable_est,
    }
