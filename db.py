"""SQLite setup and demonstration data for MicroBiz AI."""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "microbiz.db"

# Prices are Nigerian naira per selling unit. is_demo = 1 marks preloaded records.
DEMO_PRODUCTS = [
    ("Golden Penny Rice 5kg", "Provisions", 24, 7200, 8500, 8),
    ("Ijebu Garri 4kg", "Provisions", 15, 3600, 4300, 6),
    ("Kings Palm Oil 2L", "Provisions", 10, 5200, 6400, 4),
    ("Indomie Chicken Carton", "Provisions", 18, 8200, 9600, 6),
    ("Peak Milk Tin 400g", "Beverages", 40, 650, 850, 12),
    ("Dangote Sugar 1kg", "Provisions", 22, 1400, 1750, 10),
    ("Power Oil 1L", "Provisions", 9, 2600, 3200, 6),
    ("Omo Detergent 900g", "Household", 3, 1600, 2100, 6),
    ("Milo Refill 400g", "Beverages", 2, 2200, 2800, 5),
    ("Summit Water Pack (12)", "Beverages", 0, 1800, 2300, 4),
    ("Farm Fresh Eggs (crate)", "Fresh food", 4, 5400, 6500, 4),
    ("Agege Bread loaf", "Fresh food", 1, 900, 1400, 6),
]

# Quantities already deducted from the stock figures above.
DEMO_SALES = [
    ("Golden Penny Rice 5kg", 2, "2026-12-16 09:20:00"),
    ("Indomie Chicken Carton", 1, "2026-12-16 11:05:00"),
    ("Peak Milk Tin 400g", 6, "2026-12-17 08:40:00"),
    ("Dangote Sugar 1kg", 3, "2026-12-17 10:15:00"),
    ("Farm Fresh Eggs (crate)", 2, "2026-12-17 16:05:00"),
    ("Kings Palm Oil 2L", 1, "2026-12-18 09:10:00"),
    ("Agege Bread loaf", 4, "2026-12-18 09:25:00"),
    ("Summit Water Pack (12)", 2, "2026-12-18 12:40:00"),
]


def get_connection(db_path=None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path=None) -> None:
    """Create tables and load demonstration records when the database is empty."""
    with get_connection(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity >= 0),
                cost_price INTEGER NOT NULL CHECK (cost_price >= 0),
                selling_price INTEGER NOT NULL CHECK (selling_price >= 0),
                reorder_level INTEGER NOT NULL CHECK (reorder_level >= 0),
                is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
                unit_cost INTEGER NOT NULL CHECK (unit_cost >= 0),
                sold_at TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
                FOREIGN KEY (product_id) REFERENCES products (id)
            )
            """
        )

        existing = connection.execute("SELECT COUNT(*) AS count FROM products").fetchone()
        if existing["count"] > 0:
            return

        connection.executemany(
            """
            INSERT INTO products (
                name, category, quantity, cost_price, selling_price, reorder_level, is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            DEMO_PRODUCTS,
        )

        for name, quantity, sold_at in DEMO_SALES:
            product = connection.execute(
                "SELECT id, cost_price, selling_price FROM products WHERE name = ?",
                (name,),
            ).fetchone()
            if product is None:
                raise RuntimeError(f"Demonstration product missing: {name}")
            connection.execute(
                """
                INSERT INTO sales (
                    product_id, quantity, unit_price, unit_cost, sold_at, is_demo
                )
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    product["id"],
                    quantity,
                    product["selling_price"],
                    product["cost_price"],
                    sold_at,
                ),
            )
