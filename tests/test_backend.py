"""Backend checks that run without an API key or network.

Run from the project root:  python tests/test_backend.py
"""

import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# The agent tools can be tested without the Gemini SDK installed.
try:
    import google.genai  # noqa: F401
except Exception:
    google = types.ModuleType("google")
    genai = types.ModuleType("google.genai")
    genai.types = types.ModuleType("google.genai.types")
    genai.Client = object
    google.genai = genai
    sys.modules.update({"google": google, "google.genai": genai, "google.genai.types": genai.types})

import db  # noqa: E402

db.DB_PATH = Path(tempfile.mkdtemp()) / "test.db"
db.initialize_database()

import actions  # noqa: E402
import ai  # noqa: E402
import queries as q  # noqa: E402


def expect_error(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except q.SaleError as error:
        return str(error)
    raise AssertionError("expected SaleError")


def test_seed_and_totals():
    summary = q.get_business_summary()
    assert summary["transactions"] >= 40 and summary["recorded_sales"] == 0
    assert summary["gross_profit"] == summary["total_revenue"] - summary["cost_of_goods_sold"]
    assert len(q.get_sales_trend("daily")) >= 12
    debtors = {d["customer"]: d["owed"] for d in q.list_debtors()}
    assert debtors == {"Mama Tunde": 12000, "Auntie Bisi": 6500, "Mr Chidi": 4600}, debtors


def test_find_products():
    assert [p["name"] for p in q.find_products("milk")] == ["Peak Milk Tin 400g"]
    assert [p["name"] for p in q.find_products("bread")] == ["Agege Bread loaf"]
    assert [p["name"] for p in q.find_products("eggs")] == ["Farm Fresh Eggs (crate)"]
    assert len(q.find_products("oil")) == 2  # ambiguous on purpose
    assert q.find_products("laptop") == []


def test_cart_credit_and_payment():
    rice = q.find_products("rice")[0]
    sugar = q.find_products("sugar")[0]
    before = (rice["quantity"], sugar["quantity"])
    result = q.record_cart([(rice["id"], 2), (sugar["id"], 3)], customer="Ada", amount_paid=5000)
    assert result["total"] == 2 * 8500 + 3 * 1750
    assert result["owed"] == result["total"] - 5000
    after = {p["name"]: p["quantity"] for p in q.list_products()}
    assert after[rice["name"]] == before[0] - 2 and after[sugar["name"]] == before[1] - 3
    assert {d["customer"]: d["owed"] for d in q.list_debtors()}["Ada"] == result["owed"]

    assert "does not owe" in expect_error(q.record_payment, "Nobody Here", 100)
    assert "only owes" in expect_error(q.record_payment, "Ada", result["owed"] + 1)
    paid = q.record_payment("ada", 1000)
    assert paid["remaining_owed"] == result["owed"] - 1000
    q.record_payment("Ada", paid["remaining_owed"])
    assert "Ada" not in {d["customer"] for d in q.list_debtors()}


def test_validation_and_atomicity():
    water = q.find_products("water")[0]  # 0 in stock
    assert "Only 0" in expect_error(q.record_cart, [(water["id"], 1)])
    rice = q.find_products("rice")[0]
    stock_before = {p["name"]: p["quantity"] for p in q.list_products()}
    # second line fails -> the first line must not be saved either
    expect_error(q.record_cart, [(rice["id"], 1), (water["id"], 1)])
    assert stock_before == {p["name"]: p["quantity"] for p in q.list_products()}
    assert "customer" in expect_error(q.record_cart, [(rice["id"], 1)], customer="", amount_paid=0).lower()
    assert "more than" in expect_error(q.record_cart, [(rice["id"], 1)], amount_paid=999999)


def test_restock_plan():
    plan = q.get_restock_plan()
    names = [i["name"] for i in plan["items"]]
    assert "Summit Water Pack (12)" in names and plan["items"][0]["out_of_stock"]
    assert plan["total_cost"] == sum(i["estimated_cost"] for i in plan["items"])


def test_agent_propose_sale_never_writes():
    ctx = {"actions": [], "trace": []}
    count = q.get_business_summary()["transactions"]
    out = ai.run_tool(
        "propose_sale",
        {"items": [{"product_name": "milk", "quantity": 3.0}, {"product_name": "sugar", "quantity": 2}],
         "customer_name": "Ada", "payment_type": "credit"},
        ctx,
    )
    assert out["prepared"] and out["saved"] is False
    assert q.get_business_summary()["transactions"] == count  # nothing written
    action = ctx["actions"][0]
    assert action["owed"] == action["total"] == 3 * 850 + 2 * 1750
    # only the confirm step writes
    text = actions.execute_action(action)
    assert "Ada owes" in text
    assert q.get_business_summary()["transactions"] == count + 2


def test_agent_proposal_errors():
    ctx = {"actions": [], "trace": []}
    assert "more than one product" in ai.run_tool("propose_sale", {"items": [{"product_name": "oil", "quantity": 1}]}, ctx)["error"]
    assert "customer name" in ai.run_tool("propose_sale", {"items": [{"product_name": "rice", "quantity": 1}], "payment_type": "credit"}, ctx)["error"]
    assert "in stock" in ai.run_tool("propose_sale", {"items": [{"product_name": "bread", "quantity": 50}]}, ctx)["error"]
    assert "No product" in ai.run_tool("propose_sale", {"items": [{"product_name": "laptop", "quantity": 1}]}, ctx)["error"]
    assert ctx["actions"] == []
    assert "error" in ai.run_tool("delete_everything", {}, ctx)


def test_agent_low_stock_warning_and_payment_and_reminders():
    ctx = {"actions": [], "trace": []}
    out = ai.run_tool("propose_sale", {"items": [{"product_name": "bread", "quantity": 1}]}, ctx)
    assert out["low_or_out_of_stock_after_sale"]
    out = ai.run_tool("propose_payment", {"customer_name": "tunde"}, ctx)
    assert out["amount_received"] == "₦12,000" and out["still_owes_after"] == "₦0"
    out = ai.run_tool("draft_debt_reminder", {"customer_name": "Bisi"}, ctx)
    assert out["owes"] == "₦6,500"
    out = ai.run_tool("draft_restock_plan", {}, ctx)
    assert out["items"] and any(a["type"] == "restock" for a in ctx["actions"])
    assert "₦" in ai._summarise("list_debtors", ai.run_tool("list_debtors", {}, ctx))


def test_migration_from_old_database():
    import sqlite3

    old = Path(tempfile.mkdtemp()) / "old.db"
    con = sqlite3.connect(old)
    con.executescript(
        """
        CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
          category TEXT NOT NULL, quantity INTEGER NOT NULL, cost_price INTEGER NOT NULL,
          selling_price INTEGER NOT NULL, reorder_level INTEGER NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER NOT NULL,
          quantity INTEGER NOT NULL, unit_price INTEGER NOT NULL, unit_cost INTEGER NOT NULL,
          sold_at TEXT NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0);
        INSERT INTO products VALUES (1,'Rice','Provisions',5,100,150,2,1);
        INSERT INTO sales VALUES (1,1,1,150,100,'2026-12-01 10:00:00',1);
        """
    )
    con.commit(); con.close()
    db.initialize_database(old)
    assert q.get_business_summary(old)["transactions"] == 1
    assert q.list_debtors(old) == []
    q.record_cart([(1, 1)], customer="Kemi", amount_paid=0, db_path=old)
    assert q.list_debtors(old)[0]["owed"] == 150


def test_reset():
    db.reset_database()
    assert q.get_business_summary()["recorded_sales"] == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS", name)
    print("All backend tests passed.")
