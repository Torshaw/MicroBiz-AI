"""All database reads and writes.

Financial totals are calculated in SQL. The AI agent can import the read functions
and the resolve/validate helpers, but it never calls the write functions
(record_cart, record_sale, record_payment). Those run only when the owner taps Confirm.
"""

import re
from datetime import timedelta

from db import connect, get_connection, now_lagos
from formatting import naira


class SaleError(ValueError):
    """A sale or payment was rejected by validation or by the stock check."""


# --------------------------------------------------------------------------- parsing

def parse_quantity(value) -> int:
    if isinstance(value, bool) or value is None:
        raise SaleError("Enter a whole number of units.")
    if isinstance(value, float):
        if not value.is_integer():
            raise SaleError("Enter a whole number of units.")
        value = int(value)
    if isinstance(value, str):
        text = value.strip()
        if not text.isdigit():
            raise SaleError("Enter a whole number of units.")
        value = int(text)
    if not isinstance(value, int):
        raise SaleError("Enter a whole number of units.")
    if value < 1:
        raise SaleError("Quantity must be at least 1.")
    return value


def parse_amount(value, allow_zero=False) -> int:
    """Whole naira amount. Accepts 5000, 5000.0, '5,000' or '₦5000'."""
    if isinstance(value, bool) or value is None:
        raise SaleError("Enter an amount in naira.")
    if isinstance(value, str):
        value = re.sub(r"[₦,\s]", "", value)
        if not value.isdigit():
            raise SaleError("Enter an amount in naira.")
        value = int(value)
    if isinstance(value, float):
        if not value.is_integer():
            raise SaleError("Enter a whole naira amount.")
        value = int(value)
    if not isinstance(value, int):
        raise SaleError("Enter an amount in naira.")
    if value < 0 or (value == 0 and not allow_zero):
        raise SaleError("Amount must be more than ₦0.")
    return value


def clean_customer(name) -> str:
    return " ".join(str(name or "").split())[:60]


def _rows(connection, sql, params=()):
    return [dict(row) for row in connection.execute(sql, params).fetchall()]


# --------------------------------------------------------------------------- reads

def get_business_summary(db_path=None) -> dict:
    """Revenue, transactions, units sold, and gross profit from recorded sales."""
    with connect(db_path) as connection:
        summary = dict(
            connection.execute(
                """
                SELECT
                    COUNT(*) AS transactions,
                    COALESCE(SUM(quantity), 0) AS units_sold,
                    COALESCE(SUM(quantity * unit_price), 0) AS total_revenue,
                    COALESCE(SUM(quantity * unit_cost), 0) AS cost_of_goods_sold,
                    COALESCE(SUM(quantity * (unit_price - unit_cost)), 0) AS gross_profit,
                    COALESCE(SUM(is_demo), 0) AS demonstration_sales,
                    COALESCE(SUM(CASE WHEN is_demo = 0 THEN 1 ELSE 0 END), 0) AS recorded_sales
                FROM sales
                """
            ).fetchone()
        )
    summary["gross_profit_definition"] = (
        "Gross profit is total revenue minus the cost of goods sold. "
        "Net profit is not calculated because operating expenses are not recorded."
    )
    return summary


def list_products(db_path=None) -> list[dict]:
    with connect(db_path) as connection:
        return _rows(
            connection,
            """
            SELECT
                id, name, category, quantity, cost_price, selling_price,
                reorder_level, is_demo,
                CASE WHEN quantity <= reorder_level THEN 1 ELSE 0 END AS low_stock
            FROM products
            ORDER BY name
            """,
        )


def list_low_stock(db_path=None) -> list[dict]:
    return [product for product in list_products(db_path) if product["low_stock"]]


def find_products(name, db_path=None) -> list[dict]:
    """Match what an owner types ('milk', 'bread', 'Peak Milk') to inventory products.

    Tries an exact name, then a substring, then every word of the query appearing
    in the name. More than one result means the name is ambiguous.
    """
    cleaned = " ".join(str(name or "").lower().split())
    if not cleaned:
        return []
    products = list_products(db_path)
    exact = [p for p in products if p["name"].lower() == cleaned]
    if exact:
        return exact
    contains = [p for p in products if cleaned in p["name"].lower()]
    if contains:
        return contains
    tokens = [t for t in re.split(r"\W+", cleaned) if t]
    if not tokens:
        return []

    def has(token, haystack):
        return token in haystack or (token.endswith("s") and token[:-1] in haystack)

    return [p for p in products if all(has(t, p["name"].lower()) for t in tokens)]


def get_product(name, db_path=None) -> dict:
    """Find products by name and attach sales totals calculated in SQL."""
    cleaned = (name or "").strip()
    if not cleaned:
        return {"matches": [], "message": "A product name is required."}

    ids = [product["id"] for product in find_products(cleaned, db_path)]
    if not ids:
        return {"matches": [], "message": f"No product matches '{cleaned}'."}

    placeholders = ",".join("?" for _ in ids)
    with connect(db_path) as connection:
        matches = _rows(
            connection,
            f"""
            SELECT
                p.id, p.name, p.category, p.quantity, p.selling_price,
                p.reorder_level, p.is_demo,
                CASE WHEN p.quantity <= p.reorder_level THEN 1 ELSE 0 END AS low_stock,
                COALESCE(SUM(s.quantity), 0) AS units_sold,
                COALESCE(SUM(s.quantity * s.unit_price), 0) AS revenue,
                COALESCE(SUM(s.quantity * s.unit_cost), 0) AS cost_of_goods_sold,
                COALESCE(SUM(s.quantity * (s.unit_price - s.unit_cost)), 0) AS gross_profit
            FROM products AS p
            LEFT JOIN sales AS s ON s.product_id = p.id
            WHERE p.id IN ({placeholders})
            GROUP BY p.id
            ORDER BY p.name
            """,
            ids,
        )
    return {"matches": matches, "message": ""}


def list_recent_sales(limit=20, db_path=None) -> list[dict]:
    try:
        safe_limit = int(limit)
    except (TypeError, ValueError):
        safe_limit = 20
    safe_limit = min(max(safe_limit, 1), 50)

    with connect(db_path) as connection:
        return _rows(
            connection,
            """
            SELECT
                sales.id,
                products.name AS product,
                sales.quantity,
                sales.unit_price,
                sales.quantity * sales.unit_price AS revenue,
                sales.quantity * (sales.unit_price - sales.unit_cost) AS gross_profit,
                sales.customer,
                sales.quantity * sales.unit_price
                    - COALESCE(sales.amount_paid, sales.quantity * sales.unit_price) AS unpaid,
                sales.sold_at,
                sales.is_demo
            FROM sales
            JOIN products ON products.id = sales.product_id
            ORDER BY sales.sold_at DESC, sales.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        )


def get_sales_trend(period="daily", db_path=None) -> list[dict]:
    """Return actual sales performance grouped by date or month."""
    if period == "monthly":
        date_expression = "strftime('%Y-%m', sold_at)"
    else:
        date_expression = "date(sold_at)"

    sql = f"""
        SELECT
            {date_expression} AS period,
            COALESCE(SUM(quantity * unit_price), 0) AS revenue,
            COUNT(*) AS transactions,
            COALESCE(SUM(quantity), 0) AS units_sold,
            COALESCE(SUM(quantity * (unit_price - unit_cost)), 0) AS gross_profit
        FROM sales
        GROUP BY period
        ORDER BY period
    """
    with connect(db_path) as connection:
        return _rows(connection, sql)


def get_product_performance(db_path=None) -> list[dict]:
    """Return sales and gross profit performance for each product."""
    with connect(db_path) as connection:
        return _rows(
            connection,
            """
            SELECT
                products.name AS product,
                products.category AS category,
                SUM(sales.quantity) AS units_sold,
                SUM(sales.quantity * sales.unit_price) AS revenue,
                SUM(sales.quantity * sales.unit_cost) AS cost_of_goods_sold,
                SUM(sales.quantity * (sales.unit_price - sales.unit_cost)) AS gross_profit
            FROM sales
            JOIN products ON products.id = sales.product_id
            GROUP BY products.id, products.name, products.category
            ORDER BY gross_profit DESC
            """,
        )


def get_top_selling_products(limit=5, db_path=None) -> list[dict]:
    """Return the best-selling products based on actual sales records."""
    try:
        safe_limit = min(max(int(limit), 1), 20)
    except (TypeError, ValueError):
        safe_limit = 5

    with connect(db_path) as connection:
        return _rows(
            connection,
            """
            SELECT
                products.name AS product,
                SUM(sales.quantity) AS units_sold,
                SUM(sales.quantity * sales.unit_price) AS revenue,
                SUM(sales.quantity * (sales.unit_price - sales.unit_cost)) AS gross_profit
            FROM sales
            JOIN products ON products.id = sales.product_id
            GROUP BY products.id, products.name
            ORDER BY units_sold DESC, revenue DESC
            LIMIT ?
            """,
            (safe_limit,),
        )


# --------------------------------------------------------------------------- debts

_DEBTORS_SQL = """
    WITH credit AS (
        SELECT
            LOWER(customer) AS key,
            MIN(customer) AS customer,
            SUM(quantity * unit_price
                - COALESCE(amount_paid, quantity * unit_price)) AS credit_given,
            MAX(sold_at) AS last_sale,
            MIN(is_demo) AS is_demo
        FROM sales
        WHERE customer <> ''
        GROUP BY LOWER(customer)
    ),
    repaid AS (
        SELECT LOWER(customer) AS key, SUM(amount) AS repaid
        FROM payments
        GROUP BY LOWER(customer)
    )
    SELECT
        credit.customer,
        credit.credit_given,
        COALESCE(repaid.repaid, 0) AS repaid,
        credit.credit_given - COALESCE(repaid.repaid, 0) AS owed,
        credit.last_sale,
        credit.is_demo
    FROM credit
    LEFT JOIN repaid ON repaid.key = credit.key
    WHERE credit.credit_given - COALESCE(repaid.repaid, 0) > 0
    ORDER BY owed DESC
"""


def list_debtors(db_path=None) -> list[dict]:
    """Customers who still owe money: credit given minus repayments, calculated in SQL."""
    with connect(db_path) as connection:
        return _rows(connection, _DEBTORS_SQL)


def total_owed(db_path=None) -> int:
    return sum(debtor["owed"] for debtor in list_debtors(db_path))


def find_debtor(name, db_path=None):
    """Return (debtor, candidates). debtor is None when nothing or several customers match."""
    cleaned = clean_customer(name).lower()
    debtors = list_debtors(db_path)
    if not cleaned:
        return None, debtors
    exact = [d for d in debtors if d["customer"].lower() == cleaned]
    if exact:
        return exact[0], exact
    partial = [d for d in debtors if cleaned in d["customer"].lower()]
    if len(partial) == 1:
        return partial[0], partial
    return None, partial


def _owed_for(connection, customer):
    row = connection.execute(
        """
        SELECT
            COALESCE((SELECT SUM(quantity * unit_price
                                 - COALESCE(amount_paid, quantity * unit_price))
                      FROM sales WHERE LOWER(customer) = LOWER(?)), 0)
            - COALESCE((SELECT SUM(amount) FROM payments
                        WHERE LOWER(customer) = LOWER(?)), 0) AS owed,
            (SELECT MIN(customer) FROM sales WHERE LOWER(customer) = LOWER(?)) AS display
        """,
        (customer, customer, customer),
    ).fetchone()
    return row["owed"], row["display"]


def get_restock_plan(db_path=None) -> dict:
    """Restock suggestions for products at or below the reorder level.

    Rule (shown to the owner): restock up to the larger of twice the reorder level
    and the units sold in the last 7 days. Every number is calculated here, not by the AI.
    """
    cutoff = (now_lagos() - timedelta(days=7)).isoformat(sep=" ")
    with connect(db_path) as connection:
        rows = _rows(
            connection,
            """
            SELECT
                p.id, p.name, p.quantity, p.reorder_level, p.cost_price,
                COALESCE((SELECT SUM(s.quantity) FROM sales s
                          WHERE s.product_id = p.id AND s.sold_at >= ?), 0) AS units_sold_7d
            FROM products p
            WHERE p.quantity <= p.reorder_level
            """,
            (cutoff,),
        )
    items = []
    for row in rows:
        target = max(row["reorder_level"] * 2, row["units_sold_7d"])
        quantity = max(target - row["quantity"], 1)
        items.append(
            {
                "name": row["name"],
                "in_stock": row["quantity"],
                "reorder_level": row["reorder_level"],
                "units_sold_last_7_days": row["units_sold_7d"],
                "target_stock": target,
                "suggested_quantity": quantity,
                "unit_cost": row["cost_price"],
                "estimated_cost": quantity * row["cost_price"],
                "out_of_stock": row["quantity"] == 0,
            }
        )
    items.sort(key=lambda i: (not i["out_of_stock"], i["in_stock"] / max(i["reorder_level"], 1)))
    return {
        "items": items,
        "total_cost": sum(item["estimated_cost"] for item in items),
        "rule": (
            "Restock up to the larger of twice the reorder level and the units sold "
            "in the last 7 days. Cost uses your recorded cost price."
        ),
    }


# --------------------------------------------------------------------------- writes
# Only the Confirm button (via actions.py) and the Sales / Debts pages call these.

def record_cart(lines, customer="", amount_paid=None, db_path=None) -> dict:
    """Save one or more sale lines and reduce stock in a single database transaction.

    lines: [(product_id, quantity), ...]
    amount_paid: None = paid in full, otherwise the naira paid now (0 = all on credit).
    """
    if not lines:
        raise SaleError("Add at least one product.")

    merged = {}
    for product_id, quantity in lines:
        try:
            product_id = int(product_id)
        except (TypeError, ValueError) as error:
            raise SaleError("Select a product from inventory.") from error
        merged[product_id] = merged.get(product_id, 0) + parse_quantity(quantity)

    customer = clean_customer(customer)

    connection = None
    try:
        connection = get_connection(db_path)
        connection.execute("BEGIN IMMEDIATE")

        priced = []
        for product_id, quantity in merged.items():
            product = connection.execute(
                "SELECT id, name, quantity, cost_price, selling_price FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if product is None:
                raise SaleError("Select a product that exists in inventory.")
            if quantity > product["quantity"]:
                raise SaleError(
                    f"Only {product['quantity']} unit(s) of {product['name']} are available."
                )
            priced.append((product, quantity))

        total = sum(quantity * product["selling_price"] for product, quantity in priced)

        if amount_paid is None:
            paid = total
        else:
            paid = parse_amount(amount_paid, allow_zero=True)
            if paid > total:
                raise SaleError(f"Amount paid cannot be more than the total of {naira(total)}.")
        if paid < total and not customer:
            raise SaleError("Enter the customer's name for a credit or part-payment sale.")

        sold_at = now_lagos().isoformat(sep=" ")
        remaining_paid = paid
        saved = []
        for product, quantity in priced:
            line_total = quantity * product["selling_price"]
            line_paid = min(line_total, remaining_paid)
            remaining_paid -= line_paid
            cursor = connection.execute(
                """
                INSERT INTO sales (
                    product_id, quantity, unit_price, unit_cost, sold_at,
                    is_demo, customer, amount_paid
                )
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    product["id"],
                    quantity,
                    product["selling_price"],
                    product["cost_price"],
                    sold_at,
                    customer,
                    None if paid == total else line_paid,
                ),
            )
            updated = connection.execute(
                "UPDATE products SET quantity = quantity - ? WHERE id = ? AND quantity >= ?",
                (quantity, product["id"], quantity),
            )
            if updated.rowcount != 1:
                raise SaleError("Stock changed before the sale could be saved. Please try again.")
            saved.append(
                {
                    "sale_id": cursor.lastrowid,
                    "product": product["name"],
                    "quantity": quantity,
                    "unit_price": product["selling_price"],
                    "revenue": line_total,
                    "gross_profit": quantity * (product["selling_price"] - product["cost_price"]),
                    "remaining_quantity": product["quantity"] - quantity,
                }
            )

        connection.commit()
        return {
            "lines": saved,
            "customer": customer,
            "total": total,
            "amount_paid": paid,
            "owed": total - paid,
            "gross_profit": sum(line["gross_profit"] for line in saved),
        }
    except Exception:
        if connection is not None:
            connection.rollback()
        raise
    finally:
        if connection is not None:
            connection.close()


def record_sale(product_id, quantity, customer="", amount_paid=None, db_path=None) -> dict:
    """Single-product sale used by the Sales page."""
    result = record_cart([(product_id, quantity)], customer, amount_paid, db_path)
    line = result["lines"][0]
    return {**line, "is_demo": 0, "owed": result["owed"], "customer": result["customer"]}


def record_payment(customer, amount, db_path=None) -> dict:
    """Record money received from a customer who owes the shop."""
    customer = clean_customer(customer)
    if not customer:
        raise SaleError("Select the customer who is paying.")
    amount = parse_amount(amount)

    connection = get_connection(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        owed, display = _owed_for(connection, customer)
        if display is None or owed <= 0:
            raise SaleError(f"{customer} does not owe anything.")
        if amount > owed:
            raise SaleError(f"{display} only owes {naira(owed)}.")
        connection.execute(
            "INSERT INTO payments (customer, amount, paid_at, is_demo) VALUES (?, ?, ?, 0)",
            (display, amount, now_lagos().isoformat(sep=" ")),
        )
        connection.commit()
        return {"customer": display, "amount": amount, "remaining_owed": owed - amount}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
