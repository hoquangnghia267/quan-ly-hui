import sqlite3
import os
from typing import List, Dict, Optional, Any

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hui_data.db")


class HuiDatabase:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_db(self):
        with self.get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS hui_chains (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    denomination REAL NOT NULL,
                    total_members INTEGER NOT NULL,
                    start_date TEXT NOT NULL,
                    cycle_type TEXT NOT NULL DEFAULT 'Tháng',
                    commission_type TEXT NOT NULL DEFAULT 'fixed',
                    commission_value REAL NOT NULL DEFAULT 0,
                    min_bid REAL NOT NULL DEFAULT 0,
                    bank_interest_rate REAL NOT NULL DEFAULT 5.5,
                    status TEXT NOT NULL DEFAULT 'Đang chạy',
                    picked_period INTEGER DEFAULT 0,
                    picked_bid REAL DEFAULT 0,
                    picked_amount REAL DEFAULT 0,
                    note TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Tự động thêm cột min_bid nếu database cũ chưa có
            cols = [
                r["name"]
                for r in conn.execute("PRAGMA table_info(hui_chains)").fetchall()
            ]
            if "min_bid" not in cols:
                conn.execute(
                    "ALTER TABLE hui_chains ADD COLUMN min_bid REAL NOT NULL DEFAULT 0"
                )
                # Cập nhật mặc định 10% mệnh giá cho các dây hiện có nếu min_bid = 0
                conn.execute(
                    "UPDATE hui_chains SET min_bid = denomination * 0.1 WHERE min_bid = 0 OR min_bid = 110000"
                )

            conn.execute("""
                CREATE TABLE IF NOT EXISTS hui_periods (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chain_id INTEGER NOT NULL,
                    period_number INTEGER NOT NULL,
                    pay_date TEXT NOT NULL,
                    bid_amount REAL NOT NULL DEFAULT 0,
                    is_my_pick INTEGER NOT NULL DEFAULT 0,
                    my_status TEXT NOT NULL DEFAULT 'Hụi sống',
                    amount_paid REAL NOT NULL DEFAULT 0,
                    amount_received REAL NOT NULL DEFAULT 0,
                    winner_name TEXT DEFAULT '',
                    note TEXT DEFAULT '',
                    UNIQUE(chain_id, period_number),
                    FOREIGN KEY (chain_id) REFERENCES hui_chains(id) ON DELETE CASCADE
                )
            """)
            conn.commit()

    # --- Quản lý Dây Hụi ---
    def add_chain(
        self,
        name: str,
        denomination: float,
        total_members: int,
        start_date: str,
        cycle_type: str = "Tháng",
        commission_type: str = "fixed",
        commission_value: float = 0.0,
        min_bid: float = 0.0,
        bank_interest_rate: float = 5.5,
        note: str = "",
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO hui_chains (
                    name, denomination, total_members, start_date,
                    cycle_type, commission_type, commission_value,
                    min_bid, bank_interest_rate, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    denomination,
                    total_members,
                    start_date,
                    cycle_type,
                    commission_type,
                    commission_value,
                    min_bid,
                    bank_interest_rate,
                    note,
                ),
            )
            conn.commit()
            return cursor.lastrowid

    def update_chain(
        self,
        chain_id: int,
        name: str,
        denomination: float,
        total_members: int,
        start_date: str,
        cycle_type: str,
        commission_type: str,
        commission_value: float,
        min_bid: float,
        bank_interest_rate: float,
        status: str,
        note: str = "",
    ):
        with self.get_connection() as conn:
            conn.execute(
                """
                UPDATE hui_chains
                SET name = ?, denomination = ?, total_members = ?, start_date = ?,
                    cycle_type = ?, commission_type = ?, commission_value = ?,
                    min_bid = ?, bank_interest_rate = ?, status = ?, note = ?
                WHERE id = ?
                """,
                (
                    name,
                    denomination,
                    total_members,
                    start_date,
                    cycle_type,
                    commission_type,
                    commission_value,
                    min_bid,
                    bank_interest_rate,
                    status,
                    note,
                    chain_id,
                ),
            )
            conn.commit()
            self._sync_chain_pick_status(chain_id)

    def delete_chain(self, chain_id: int):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM hui_chains WHERE id = ?", (chain_id,))
            conn.commit()

    def get_all_chains(self) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM hui_chains ORDER BY id DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_chain(self, chain_id: int) -> Optional[Dict[str, Any]]:
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM hui_chains WHERE id = ?", (chain_id,)
            ).fetchone()
            return dict(row) if row else None

    # --- Quản lý Kỳ Đóng Hụi ---
    def upsert_period(
        self,
        chain_id: int,
        period_number: int,
        pay_date: str,
        bid_amount: float,
        is_my_pick: int,
        my_status: str,
        amount_paid: float,
        amount_received: float = 0.0,
        winner_name: str = "",
        note: str = "",
    ):
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO hui_periods (
                    chain_id, period_number, pay_date, bid_amount,
                    is_my_pick, my_status, amount_paid, amount_received,
                    winner_name, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chain_id, period_number) DO UPDATE SET
                    pay_date = excluded.pay_date,
                    bid_amount = excluded.bid_amount,
                    is_my_pick = excluded.is_my_pick,
                    my_status = excluded.my_status,
                    amount_paid = excluded.amount_paid,
                    amount_received = excluded.amount_received,
                    winner_name = excluded.winner_name,
                    note = excluded.note
                """,
                (
                    chain_id,
                    period_number,
                    pay_date,
                    bid_amount,
                    is_my_pick,
                    my_status,
                    amount_paid,
                    amount_received,
                    winner_name,
                    note,
                ),
            )
            conn.commit()
        self._sync_chain_pick_status(chain_id)

    def delete_period(self, period_id: int, chain_id: int):
        with self.get_connection() as conn:
            conn.execute("DELETE FROM hui_periods WHERE id = ?", (period_id,))
            conn.commit()
        self._sync_chain_pick_status(chain_id)

    def get_periods(self, chain_id: int) -> List[Dict[str, Any]]:
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM hui_periods WHERE chain_id = ? ORDER BY period_number ASC",
                (chain_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def _sync_chain_pick_status(self, chain_id: int):
        """Đồng bộ thông tin kỳ mình hốt trên bảng hui_chains."""
        with self.get_connection() as conn:
            chain = conn.execute(
                "SELECT * FROM hui_chains WHERE id = ?", (chain_id,)
            ).fetchone()
            if not chain:
                return
            pick_row = conn.execute(
                "SELECT * FROM hui_periods WHERE chain_id = ? AND is_my_pick = 1 ORDER BY period_number ASC LIMIT 1",
                (chain_id,),
            ).fetchone()
            count_periods = conn.execute(
                "SELECT COUNT(*) as cnt FROM hui_periods WHERE chain_id = ?",
                (chain_id,),
            ).fetchone()["cnt"]

            if pick_row:
                picked_period = pick_row["period_number"]
                picked_bid = pick_row["bid_amount"]
                picked_amount = pick_row["amount_received"]
                status = "Đã mãn" if count_periods >= chain["total_members"] else "Đã hốt (đang đóng chết)"
            else:
                picked_period = 0
                picked_bid = 0.0
                picked_amount = 0.0
                status = "Đã mãn" if count_periods >= chain["total_members"] else "Đang chạy (hụi sống)"

            conn.execute(
                """
                UPDATE hui_chains
                SET picked_period = ?, picked_bid = ?, picked_amount = ?, status = ?
                WHERE id = ?
                """,
                (picked_period, picked_bid, picked_amount, status, chain_id),
            )
            conn.commit()
