"""All database reads and the single sales write.

Financial totals are calculated in SQL. The assistant imports only the read functions.
"""

from datetime import datetime

from db import get_connection


class SaleError(ValueError):
    """A sale was rejected by validation or by the stock check."""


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


def _rows(connection, sql, params=()):
    return [dict(row) for row in connection.execute(sql, params).fetchall()]


def get_business_summary(db_path=None) -> dict:
    """Revenue, transactions, units sold, and gross profit from recorded sales."""
    with get_connection(db_path) as connection:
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
    with get_connection(db_path) as connection:
        products = _rows(
            connection,
            """
            SELECT
                id,
                name,
                category,
                quantity,
                cost_price,
                selling_price,
                reorder_level,
                is_demo,
                CASE WHEN quantity <= reorder_level THEN 1 ELSE 0 END AS low_stock
            FROM products
            ORDER BY name
            """,
        )
    return products


def list_low_stock(db_path=None) -> list[dict]:
    return [product for product in list_products(db_path) if product["low_stock"]]


def get_product(name, db_path=None) -> dict:
    """Find products by name and attach sales totals calculated in SQL."""
    cleaned = (name or "").strip()
    if not cleaned:
        return {"matches": [], "message": "A product name is required."}

    with get_connection(db_path) as connection:
        matches = _rows(
            connection,
            """
            SELECT
                p.id,
                p.name,
                p.category,
                p.quantity,
                p.selling_price,
                p.reorder_level,
                p.is_demo,
                CASE WHEN p.quantity <= p.reorder_level THEN 1 ELSE 0 END AS low_stock,
                COALESCE(SUM(s.quantity), 0) AS units_sold,
                COALESCE(SUM(s.quantity * s.unit_price), 0) AS revenue,
                COALESCE(SUM(s.quantity * s.unit_cost), 0) AS cost_of_goods_sold,
                COALESCE(SUM(s.quantity * (s.unit_price - s.unit_cost)), 0) AS gross_profit
            FROM products AS p
            LEFT JOIN sales AS s ON s.product_id = p.id
            WHERE LOWER(p.name) LIKE '%' || LOWER(?) || '%'
            GROUP BY p.id
            ORDER BY p.name
            """,
            (cleaned,),
        )
    if not matches:
        return {"matches": [], "message": f"No product matches '{cleaned}'."}
    return {"matches": matches, "message": ""}


def list_recent_sales(limit=20, db_path=None) -> list[dict]:
    try:
        safe_limit = int(limit)
    except (TypeError, ValueError):
        safe_limit = 20
    safe_limit = min(max(safe_limit, 1), 50)

    with get_connection(db_path) as connection:
        sales = _rows(
            connection,
            """
            SELECT
                sales.id,
                products.name AS product,
                sales.quantity,
                sales.unit_price,
                sales.quantity * sales.unit_price AS revenue,
                sales.quantity * (sales.unit_price - sales.unit_cost) AS gross_profit,
                sales.sold_at,
                sales.is_demo
            FROM sales
            JOIN products ON products.id = sales.product_id
            ORDER BY sales.sold_at DESC, sales.id DESC
            LIMIT ?
            """,
            (safe_limit,),
        )
    return sales


def record_sale(product_id, quantity, db_path=None) -> dict:
    """Save one sale and reduce stock in a single database transaction."""
    quantity = parse_quantity(quantity)
    try:
        product_id = int(product_id)
    except (TypeError, ValueError) as error:
        raise SaleError("Select a product from inventory.") from error

    connection = get_connection(db_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        product = connection.execute(
            """
            SELECT id, name, quantity, cost_price, selling_price
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        if product is None:
            raise SaleError("Select a product that exists in inventory.")
        if quantity > product["quantity"]:
            raise SaleError(
                f"Only {product['quantity']} unit(s) of {product['name']} are available."
            )

        sold_at = datetime.now().replace(microsecond=0).isoformat(sep=" ")
        cursor = connection.execute(
            """
            INSERT INTO sales (
                product_id, quantity, unit_price, unit_cost, sold_at, is_demo
            )
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (
                product["id"],
                quantity,
                product["selling_price"],
                product["cost_price"],
                sold_at,
            ),
        )
        updated = connection.execute(
            """
            UPDATE products
            SET quantity = quantity - ?
            WHERE id = ? AND quantity >= ?
            """,
            (quantity, product["id"], quantity),
        )
        if updated.rowcount != 1:
            raise SaleError("Stock changed before the sale could be saved. Please try again.")

        connection.commit()
        return {
            "sale_id": cursor.lastrowid,
            "product": product["name"],
            "quantity": quantity,
            "unit_price": product["selling_price"],
            "revenue": quantity * product["selling_price"],
            "gross_profit": quantity * (product["selling_price"] - product["cost_price"]),
            "remaining_quantity": product["quantity"] - quantity,
            "is_demo": 0,
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
