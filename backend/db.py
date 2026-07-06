"""
db.py — ProcureMind data layer.

Responsibilities:
    - Own the single SQLite database file used by every MCP server.
    - Create the schema idempotently on import/startup.
    - Seed realistic sample data exactly once (never overwrites existing rows).
    - Expose typed, narrow helper functions for each MCP server to call.

Design notes:
    - No agent or FastAPI code lives here. This module is pure data access,
      so it can be imported by every MCP server without pulling in ADK,
      FastAPI, or any LLM dependency.
    - Every write path uses parameterized queries — never string-formatted SQL.
    - Connections are opened per-call via a context manager rather than held
      globally, which keeps this safe under FastAPI's async/threaded workers
      and Cloud Run's concurrent request model.
    - Rows are returned as plain dicts (via sqlite3.Row -> dict), not raw
      tuples, so downstream MCP tool handlers can json.dumps() them directly.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator, Optional

logger = logging.getLogger("procuremind.db")

DB_PATH = Path(__file__).resolve().parent / "procuremind.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS suppliers (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    name                TEXT NOT NULL UNIQUE,
    category            TEXT NOT NULL,
    region              TEXT NOT NULL,
    unit_price          REAL NOT NULL CHECK (unit_price > 0),
    lead_time_days      INTEGER NOT NULL CHECK (lead_time_days >= 0),
    quality_rating      REAL NOT NULL CHECK (quality_rating BETWEEN 0 AND 5),
    reliability_score    REAL NOT NULL CHECK (reliability_score BETWEEN 0 AND 1),
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS inventory (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    sku                 TEXT NOT NULL UNIQUE,
    item_name           TEXT NOT NULL,
    category            TEXT NOT NULL,
    quantity_on_hand    INTEGER NOT NULL CHECK (quantity_on_hand >= 0),
    reorder_threshold   INTEGER NOT NULL CHECK (reorder_threshold >= 0),
    unit                TEXT NOT NULL DEFAULT 'units'
);

CREATE TABLE IF NOT EXISTS budgets (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    department          TEXT NOT NULL,
    fiscal_year         INTEGER NOT NULL,
    total_budget        REAL NOT NULL CHECK (total_budget >= 0),
    spent               REAL NOT NULL DEFAULT 0 CHECK (spent >= 0),
    UNIQUE (department, fiscal_year)
);

CREATE TABLE IF NOT EXISTS warehouse_capacity (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    warehouse_name      TEXT NOT NULL,
    slot_date           TEXT NOT NULL,
    capacity_units      INTEGER NOT NULL CHECK (capacity_units >= 0),
    reserved_units      INTEGER NOT NULL DEFAULT 0 CHECK (reserved_units >= 0),
    UNIQUE (warehouse_name, slot_date)
);

CREATE TABLE IF NOT EXISTS delay_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id         INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
    event_type          TEXT NOT NULL,
    description         TEXT NOT NULL,
    delay_days          INTEGER NOT NULL CHECK (delay_days >= 0),
    reported_at         TEXT NOT NULL DEFAULT (datetime('now')),
    active              INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_suppliers_category ON suppliers(category);
CREATE INDEX IF NOT EXISTS idx_delay_events_supplier ON delay_events(supplier_id, active);
CREATE INDEX IF NOT EXISTS idx_warehouse_date ON warehouse_capacity(slot_date);
"""


# --------------------------------------------------------------------------- #
# Connection handling
# --------------------------------------------------------------------------- #

@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """
    Yield a SQLite connection configured for dict-like rows and enforced
    foreign keys. Commits on clean exit, rolls back on exception.
    """
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    return dict(row) if row is not None else None


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


# --------------------------------------------------------------------------- #
# Schema + seeding
# --------------------------------------------------------------------------- #

def init_db() -> None:
    """Create all tables and indexes if they don't already exist. Idempotent."""
    with get_connection() as conn:
        conn.executescript(SCHEMA)
    logger.info("Schema ensured at %s", DB_PATH)


def _is_seeded(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT COUNT(*) AS n FROM suppliers").fetchone()
    return row["n"] > 0


def seed_data(force: bool = False) -> None:
    """
    Populate sample data for suppliers, inventory, budgets, warehouse
    capacity, and delay events.

    Safe to call on every startup: it no-ops if data already exists,
    unless force=True, in which case existing rows are wiped first.
    """
    with get_connection() as conn:
        if _is_seeded(conn) and not force:
            logger.info("Database already seeded, skipping.")
            return

        if force:
            for table in (
                "delay_events",
                "warehouse_capacity",
                "budgets",
                "inventory",
                "suppliers",
            ):
                conn.execute(f"DELETE FROM {table}")
            logger.info("Existing data cleared (force=True).")

        _seed_suppliers(conn)
        _seed_inventory(conn)
        _seed_budgets(conn)
        _seed_warehouse_capacity(conn)
        _seed_delay_events(conn)

    logger.info("Seed data inserted.")


def _seed_suppliers(conn: sqlite3.Connection) -> None:
    suppliers = [
        # name, category, region, unit_price, lead_time_days, quality_rating, reliability_score
        ("Global Components Ltd", "electronics", "APAC", 4.20, 14, 4.3, 0.91),
        ("Pacific Rim Supply Co", "electronics", "APAC", 3.85, 21, 3.9, 0.83),
        ("EuroTech Parts", "electronics", "EMEA", 4.75, 9, 4.6, 0.95),
        ("Atlas Manufacturing", "raw_materials", "NA", 2.10, 7, 4.1, 0.89),
        ("Summit Industrial Supply", "raw_materials", "NA", 1.95, 12, 3.7, 0.78),
        ("Nordic Materials AB", "raw_materials", "EMEA", 2.40, 10, 4.4, 0.92),
        ("Redwood Packaging Inc", "packaging", "NA", 0.85, 5, 4.0, 0.88),
        ("Shenzhen Fast Supply", "electronics", "APAC", 3.40, 18, 3.5, 0.72),
        ("Meridian Logistics Parts", "packaging", "EMEA", 0.95, 6, 4.2, 0.90),
        ("Prairie Steel Works", "raw_materials", "NA", 2.65, 15, 4.5, 0.94),
        ("TransAsia Electronics", "electronics", "APAC", 3.60, 16, 3.8, 0.80),
        ("Baltic Component Group", "electronics", "EMEA", 4.05, 11, 4.0, 0.86),
    ]
    conn.executemany(
        """
        INSERT INTO suppliers
            (name, category, region, unit_price, lead_time_days, quality_rating, reliability_score)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        suppliers,
    )


def _seed_inventory(conn: sqlite3.Connection) -> None:
    items = [
        # sku, item_name, category, quantity_on_hand, reorder_threshold, unit
        ("SKU-1001", "Microcontroller Unit X200", "electronics", 850, 500, "units"),
        ("SKU-1002", "Capacitor Pack 10uF", "electronics", 3200, 1500, "units"),
        ("SKU-2001", "Aluminum Sheet 2mm", "raw_materials", 420, 300, "sheets"),
        ("SKU-2002", "Industrial Steel Rod", "raw_materials", 180, 250, "rods"),
        ("SKU-3001", "Corrugated Shipping Box M", "packaging", 6400, 2000, "units"),
        ("SKU-3002", "Bubble Wrap Roll 100m", "packaging", 90, 100, "rolls"),
    ]
    conn.executemany(
        """
        INSERT INTO inventory
            (sku, item_name, category, quantity_on_hand, reorder_threshold, unit)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        items,
    )


def _seed_budgets(conn: sqlite3.Connection) -> None:
    year = datetime.now().year
    budgets = [
        # department, fiscal_year, total_budget, spent
        ("procurement", year, 500_000.00, 187_500.00),
        ("engineering", year, 250_000.00, 96_000.00),
        ("operations", year, 180_000.00, 142_300.00),
        ("logistics", year, 120_000.00, 41_750.00),
    ]
    conn.executemany(
        """
        INSERT INTO budgets (department, fiscal_year, total_budget, spent)
        VALUES (?, ?, ?, ?)
        """,
        budgets,
    )


def _seed_warehouse_capacity(conn: sqlite3.Connection) -> None:
    warehouses = ["Central Distribution Hub", "West Coast Facility"]
    today = date.today()
    rows = []
    for wh in warehouses:
        for offset in range(14):  # next 14 days of receiving slots
            slot_date = (today + timedelta(days=offset)).isoformat()
            capacity = 1000 if wh == "Central Distribution Hub" else 650
            # Stagger a few days to already be partially booked for realism.
            reserved = capacity // 3 if offset in (1, 3, 4, 8) else 0
            rows.append((wh, slot_date, capacity, reserved))
    conn.executemany(
        """
        INSERT INTO warehouse_capacity (warehouse_name, slot_date, capacity_units, reserved_units)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )


def _seed_delay_events(conn: sqlite3.Connection) -> None:
    # Reference a couple of suppliers by name -> id lookup so seed data stays
    # readable instead of hardcoding fragile row ids.
    name_to_id = {
        row["name"]: row["id"]
        for row in conn.execute("SELECT id, name FROM suppliers").fetchall()
    }
    events = [
        (
            name_to_id["Shenzhen Fast Supply"],
            "port_congestion",
            "Reported congestion at origin port adding delays to outbound shipments.",
            6,
            1,
        ),
        (
            name_to_id["Pacific Rim Supply Co"],
            "customs_hold",
            "Recent shipments held in customs longer than average clearance time.",
            4,
            1,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO delay_events (supplier_id, event_type, description, delay_days, active)
        VALUES (?, ?, ?, ?, ?)
        """,
        events,
    )


def init_and_seed(force_reseed: bool = False) -> None:
    """Convenience entrypoint: ensure schema, then seed if needed. Call this on app startup."""
    init_db()
    seed_data(force=force_reseed)


# --------------------------------------------------------------------------- #
# Query helpers — Supplier
# --------------------------------------------------------------------------- #

def get_all_suppliers() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()
        return _rows_to_dicts(rows)


def get_suppliers_by_category(category: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM suppliers WHERE category = ? ORDER BY unit_price ASC",
            (category,),
        ).fetchall()
        return _rows_to_dicts(rows)


def get_supplier_by_id(supplier_id: int) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM suppliers WHERE id = ?", (supplier_id,)
        ).fetchone()
        return _row_to_dict(row)


def get_supplier_by_name(name: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM suppliers WHERE name = ?", (name,)
        ).fetchone()
        return _row_to_dict(row)


# --------------------------------------------------------------------------- #
# Query helpers — Inventory
# --------------------------------------------------------------------------- #

def get_inventory_item(sku: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM inventory WHERE sku = ?", (sku,)
        ).fetchone()
        return _row_to_dict(row)


def get_low_stock_items() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM inventory WHERE quantity_on_hand <= reorder_threshold"
        ).fetchall()
        return _rows_to_dicts(rows)


# --------------------------------------------------------------------------- #
# Query helpers — Budgets (Finance MCP)
# --------------------------------------------------------------------------- #

def get_budget(department: str, fiscal_year: Optional[int] = None) -> Optional[dict[str, Any]]:
    fiscal_year = fiscal_year or datetime.now().year
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM budgets WHERE department = ? AND fiscal_year = ?",
            (department, fiscal_year),
        ).fetchone()
        result = _row_to_dict(row)
        if result is not None:
            result["remaining"] = round(result["total_budget"] - result["spent"], 2)
        return result


def check_budget_availability(
    department: str, amount: float, fiscal_year: Optional[int] = None
) -> dict[str, Any]:
    """
    Returns a decision dict indicating whether `amount` can be approved
    against the department's remaining budget. Does not mutate state —
    call record_expenditure() separately to commit an approved spend.
    """
    budget = get_budget(department, fiscal_year)
    if budget is None:
        return {
            "approved": False,
            "reason": f"No budget record found for department '{department}'.",
            "remaining": 0.0,
        }
    approved = amount <= budget["remaining"]
    return {
        "approved": approved,
        "reason": "Within remaining budget." if approved else "Amount exceeds remaining budget.",
        "remaining": budget["remaining"],
        "requested": round(amount, 2),
    }


def record_expenditure(
    department: str, amount: float, fiscal_year: Optional[int] = None
) -> dict[str, Any]:
    """Commit an approved spend against a department's budget. Raises if it would go negative."""
    fiscal_year = fiscal_year or datetime.now().year
    with get_connection() as conn:
        row = conn.execute(
            "SELECT total_budget, spent FROM budgets WHERE department = ? AND fiscal_year = ?",
            (department, fiscal_year),
        ).fetchone()
        if row is None:
            raise ValueError(f"No budget record for department '{department}' in {fiscal_year}.")
        new_spent = row["spent"] + amount
        if new_spent > row["total_budget"]:
            raise ValueError("Expenditure would exceed total budget.")
        conn.execute(
            "UPDATE budgets SET spent = ? WHERE department = ? AND fiscal_year = ?",
            (new_spent, department, fiscal_year),
        )
        return {
            "department": department,
            "fiscal_year": fiscal_year,
            "spent": round(new_spent, 2),
            "remaining": round(row["total_budget"] - new_spent, 2),
        }


# --------------------------------------------------------------------------- #
# Query helpers — Warehouse (Warehouse MCP)
# --------------------------------------------------------------------------- #

def get_capacity(warehouse_name: str, slot_date: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM warehouse_capacity WHERE warehouse_name = ? AND slot_date = ?",
            (warehouse_name, slot_date),
        ).fetchone()
        result = _row_to_dict(row)
        if result is not None:
            result["available_units"] = result["capacity_units"] - result["reserved_units"]
        return result


def list_upcoming_capacity(warehouse_name: Optional[str] = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if warehouse_name:
            rows = conn.execute(
                """
                SELECT * FROM warehouse_capacity
                WHERE warehouse_name = ? AND slot_date >= ?
                ORDER BY slot_date ASC
                """,
                (warehouse_name, date.today().isoformat()),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM warehouse_capacity
                WHERE slot_date >= ?
                ORDER BY warehouse_name, slot_date ASC
                """,
                (date.today().isoformat(),),
            ).fetchall()
        results = _rows_to_dicts(rows)
        for r in results:
            r["available_units"] = r["capacity_units"] - r["reserved_units"]
        return results


def reserve_slot(warehouse_name: str, slot_date: str, units: int) -> dict[str, Any]:
    """Reserve `units` of receiving capacity for a given warehouse/date. Raises if insufficient."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT capacity_units, reserved_units FROM warehouse_capacity "
            "WHERE warehouse_name = ? AND slot_date = ?",
            (warehouse_name, slot_date),
        ).fetchone()
        if row is None:
            raise ValueError(f"No capacity record for {warehouse_name} on {slot_date}.")
        available = row["capacity_units"] - row["reserved_units"]
        if units > available:
            raise ValueError(
                f"Insufficient capacity: requested {units}, available {available}."
            )
        new_reserved = row["reserved_units"] + units
        conn.execute(
            "UPDATE warehouse_capacity SET reserved_units = ? "
            "WHERE warehouse_name = ? AND slot_date = ?",
            (new_reserved, warehouse_name, slot_date),
        )
        return {
            "warehouse_name": warehouse_name,
            "slot_date": slot_date,
            "units_reserved": units,
            "remaining_available": row["capacity_units"] - new_reserved,
        }


# --------------------------------------------------------------------------- #
# Query helpers — Risk / delay events (Risk MCP)
# --------------------------------------------------------------------------- #

def get_delay_events_for_supplier(
    supplier_id: int, include_resolved: bool = True
) -> list[dict[str, Any]]:
    """
    Full delay/incident history for one supplier, used by the Supplier MCP's
    get_supplier_history tool. Unlike get_active_delay_events(), this can
    include resolved (inactive) events so callers can see a track record,
    not just current problems.
    """
    with get_connection() as conn:
        if include_resolved:
            rows = conn.execute(
                "SELECT * FROM delay_events WHERE supplier_id = ? ORDER BY reported_at DESC",
                (supplier_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM delay_events WHERE supplier_id = ? AND active = 1 "
                "ORDER BY reported_at DESC",
                (supplier_id,),
            ).fetchall()
        return _rows_to_dicts(rows)


def get_active_delay_events(supplier_id: Optional[int] = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if supplier_id is not None:
            rows = conn.execute(
                "SELECT * FROM delay_events WHERE active = 1 AND supplier_id = ? "
                "ORDER BY reported_at DESC",
                (supplier_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM delay_events WHERE active = 1 ORDER BY reported_at DESC"
            ).fetchall()
        return _rows_to_dicts(rows)


def simulate_supplier_delay(
    supplier_id: int, event_type: str, description: str, delay_days: int
) -> dict[str, Any]:
    """
    Insert a new active delay event for a supplier. This is the write path
    used by the UI's "Simulate Supplier Delay" button to trigger a live
    Risk Agent re-evaluation during the demo.
    """
    with get_connection() as conn:
        supplier = conn.execute(
            "SELECT id, name FROM suppliers WHERE id = ?", (supplier_id,)
        ).fetchone()
        if supplier is None:
            raise ValueError(f"No supplier with id {supplier_id}.")
        cursor = conn.execute(
            """
            INSERT INTO delay_events (supplier_id, event_type, description, delay_days, active)
            VALUES (?, ?, ?, ?, 1)
            """,
            (supplier_id, event_type, description, delay_days),
        )
        return {
            "id": cursor.lastrowid,
            "supplier_id": supplier_id,
            "supplier_name": supplier["name"],
            "event_type": event_type,
            "description": description,
            "delay_days": delay_days,
        }


def resolve_delay_event(event_id: int) -> None:
    """Mark a delay event inactive (e.g., once a supplier recovers)."""
    with get_connection() as conn:
        conn.execute("UPDATE delay_events SET active = 0 WHERE id = ?", (event_id,))


# --------------------------------------------------------------------------- #
# Manual run: `python db.py` initializes and seeds the database standalone.
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    init_and_seed()
    print(f"Database ready at {DB_PATH}")
    print(f"Suppliers seeded: {len(get_all_suppliers())}")