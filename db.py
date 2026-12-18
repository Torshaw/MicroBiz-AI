"""SQLite setup and demonstration data for MicroBiz AI."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "data" / "microbiz.db"

# Nigeria uses West Africa Time all year (UTC+1, no daylight saving).
LAGOS = timezone(timedelta(hours=1))


def now_lagos() -> datetime:
    """Current Lagos time as a naive datetime, so stored times match the shop's clock."""
    return datetime.now(LAGOS).replace(tzinfo=None, microsecond=0)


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

# (product, quantity, days_ago, "HH:MM", customer, amount_paid)
# amount_paid None = paid in full. A number = part payment (0 = sold fully on credit).
# Stock figures above are the CURRENT stock, so these sales do not change them.
DEMO_SALES = [
    ("Golden Penny Rice 5kg", 3, 13, "08:50", "", None),
    ("Peak Milk Tin 400g", 5, 13, "10:20", "", None),
    ("Dangote Sugar 1kg", 2, 13, "15:00", "", None),
    ("Indomie Chicken Carton", 2, 12, "09:30", "", None),
    ("Ijebu Garri 4kg", 3, 12, "11:10", "", None),
    ("Agege Bread loaf", 6, 12, "08:15", "", None),
    ("Farm Fresh Eggs (crate)", 2, 11, "12:00", "", None),
    ("Kings Palm Oil 2L", 1, 11, "14:30", "", None),
    ("Peak Milk Tin 400g", 4, 11, "16:45", "", None),
    ("Golden Penny Rice 5kg", 2, 10, "09:00", "", None),
    ("Dangote Sugar 1kg", 4, 10, "10:40", "", None),
    ("Agege Bread loaf", 5, 10, "08:30", "", None),
    ("Omo Detergent 900g", 3, 9, "11:00", "", None),
    ("Milo Refill 400g", 2, 9, "13:15", "", None),
    ("Peak Milk Tin 400g", 6, 9, "17:00", "", None),
    ("Ijebu Garri 4kg", 2, 8, "09:45", "", None),
    ("Summit Water Pack (12)", 3, 8, "10:30", "", None),
    ("Power Oil 1L", 2, 8, "15:20", "", None),
    ("Golden Penny Rice 5kg", 4, 7, "08:55", "", None),
    ("Indomie Chicken Carton", 1, 7, "12:10", "", None),
    ("Agege Bread loaf", 5, 7, "08:20", "", None),
    ("Peak Milk Tin 400g", 5, 6, "10:05", "", None),
    ("Farm Fresh Eggs (crate)", 3, 6, "11:50", "", None),
    ("Dangote Sugar 1kg", 3, 6, "16:10", "", None),
    ("Golden Penny Rice 5kg", 2, 5, "09:40", "Mama Tunde", 0),
    ("Kings Palm Oil 2L", 2, 5, "13:00", "", None),
    ("Summit Water Pack (12)", 4, 5, "14:10", "", None),
    ("Omo Detergent 900g", 2, 4, "10:30", "", None),
    ("Milo Refill 400g", 2, 4, "12:20", "", None),
    ("Agege Bread loaf", 6, 4, "08:25", "", None),
    ("Ijebu Garri 4kg", 3, 3, "09:15", "", None),
    ("Peak Milk Tin 400g", 6, 3, "11:45", "", None),
    ("Power Oil 1L", 1, 3, "16:00", "", None),
    ("Golden Penny Rice 5kg", 3, 2, "09:05", "", None),
    ("Indomie Chicken Carton", 1, 2, "10:50", "Mr Chidi", 5000),
    ("Dangote Sugar 1kg", 4, 2, "15:25", "", None),
    ("Peak Milk Tin 400g", 6, 1, "08:40", "", None),
    ("Dangote Sugar 1kg", 3, 1, "10:15", "", None),
    ("Farm Fresh Eggs (crate)", 1, 1, "16:05", "Auntie Bisi", 0),
    ("Kings Palm Oil 2L", 1, 0, "08:10", "", None),
    ("Agege Bread loaf", 4, 0, "08:25", "", None),
    ("Summit Water Pack (12)", 2, 0, "08:40", "", None),
]

# (customer, amount, days_ago, "HH:MM")
DEMO_PAYMENTS = [("Mama Tunde", 5000, 1, "15:30")]


@contextmanager
def connect(db_path=None):
    """Open a connection, commit on success, roll back on error, always close."""
    connection = get_connection(db_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_connection(db_path=None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _migrate(connection) -> None:
    """Upgrade a database created by an earlier version of the app."""
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(sales)")}
    if "customer" not in columns:
        connection.execute("ALTER TABLE sales ADD COLUMN customer TEXT NOT NULL DEFAULT ''")
    if "amount_paid" not in columns:
        connection.execute("ALTER TABLE sales ADD COLUMN amount_paid INTEGER")


def _timestamp(days_ago: int, clock: str) -> str:
    hour, minute = (int(part) for part in clock.split(":"))
    moment = now_lagos().replace(hour=hour, minute=minute, second=0) - timedelta(days=days_ago)
    return moment.isoformat(sep=" ")


def initialize_database(db_path=None) -> None:
    """Create tables and load demonstration records when the database is empty."""
    with connect(db_path) as connection:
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
                customer TEXT NOT NULL DEFAULT '',
                amount_paid INTEGER,
                FOREIGN KEY (product_id) REFERENCES products (id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK (amount > 0),
                paid_at TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))
            )
            """
        )
        _migrate(connection)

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

        for name, quantity, days_ago, clock, customer, amount_paid in DEMO_SALES:
            product = connection.execute(
                "SELECT id, cost_price, selling_price FROM products WHERE name = ?",
                (name,),
            ).fetchone()
            if product is None:
                raise RuntimeError(f"Demonstration product missing: {name}")
            connection.execute(
                """
                INSERT INTO sales (
                    product_id, quantity, unit_price, unit_cost, sold_at,
                    is_demo, customer, amount_paid
                )
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    product["id"],
                    quantity,
                    product["selling_price"],
                    product["cost_price"],
                    _timestamp(days_ago, clock),
                    customer,
                    amount_paid,
                ),
            )

        for customer, amount, days_ago, clock in DEMO_PAYMENTS:
            connection.execute(
                "INSERT INTO payments (customer, amount, paid_at, is_demo) VALUES (?, ?, ?, 1)",
                (customer, amount, _timestamp(days_ago, clock)),
            )


def reset_database(db_path=None) -> None:
    """Wipe everything and reload the demonstration shop (used by the demo reset button)."""
    with connect(db_path) as connection:
        connection.execute("DROP TABLE IF EXISTS payments")
        connection.execute("DROP TABLE IF EXISTS sales")
        connection.execute("DROP TABLE IF EXISTS products")
    initialize_database(db_path)
