"""AURA Wear store integration (Postgres): store_service, store_tools, store_admin, KB consistency.

Runs against a separate test database (aurawear_test) on the local Postgres started with
`npm --prefix aura/store run db:local`; it is created, migrated and seeded (with demo history) by
the store's own scripts, so the schema under test is exactly the one the store uses.
Skipped when the local Postgres isn't running.
"""
import asyncio
import os
import re
import subprocess
from datetime import timedelta

import pytest
from tc import case

PG = "postgresql://aura:aura-local@localhost:5433"
TEST_DB = "aurawear_test"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
STORE = os.path.join(ROOT, "aura", "store")
KB = os.path.join(ROOT, "aura", "backend", "uploads")
M, MT, MA, MK = "Store data (AURA Wear)", "Store tools (routing)", "Store admin API", "KB ↔ store consistency"


def _pg_up() -> bool:
    try:
        import asyncpg

        async def ping():
            c = await asyncpg.connect(f"{PG}/postgres", timeout=3)
            await c.close()
        asyncio.run(ping())
        return True
    except Exception:
        return False


PG_UP = _pg_up()
needs_pg = pytest.mark.skipif(not PG_UP, reason="local Postgres (npm run db:local) not running")


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def store_db(monkeypatch_module):
    """Fresh aurawear_test database, migrated + seeded by the store's scripts; services pointed at it."""
    import asyncpg
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    async def recreate():
        c = await asyncpg.connect(f"{PG}/postgres")
        await c.execute(f"drop database if exists {TEST_DB} with (force)")
        await c.execute(f"create database {TEST_DB}")
        await c.close()
    run(recreate())
    env = dict(os.environ, DATABASE_URL=f"{PG}/{TEST_DB}")
    npm = "npm.cmd" if os.name == "nt" else "npm"
    for args in (["run", "db:migrate"], ["run", "db:seed", "--", "--demo"]):
        r = subprocess.run([npm, *args], cwd=STORE, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]

    engine = create_async_engine(f"postgresql+asyncpg://aura:aura-local@localhost:5433/{TEST_DB}", poolclass=NullPool)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    from app.database import Base
    import app.models  # noqa: F401  (register AURA tables)

    async def aura_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    run(aura_tables())

    from app.services import store_service
    from app.routers import store_admin
    monkeypatch_module.setattr(store_service, "AsyncSessionLocal", Session)
    monkeypatch_module.setattr(store_service, "available", lambda: True)
    monkeypatch_module.setattr(store_admin, "AsyncSessionLocal", Session)
    monkeypatch_module.setattr(store_admin, "store_enabled", lambda: True)
    yield Session


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


async def _q(Session, sql, **p):
    from sqlalchemy import text
    async with Session() as db:
        return [dict(r._mapping) for r in await db.execute(text(sql), p)]


async def _x(Session, sql, **p):
    from sqlalchemy import text
    async with Session() as db:
        await db.execute(text(sql), p)
        await db.commit()


def _customer_with_returnable(Session):
    rows = run(_q(Session, """select o.customer_id::text as cid, o.order_number, oi.id as item_id from store.orders o
        join store.order_items oi on oi.order_id = o.id where o.status = 'Delivered' and not oi.final_sale
          and o.delivered_at > now() - interval '6 days'
          and not exists (select 1 from store.returns r where r.order_item_id = oi.id) limit 1"""))
    if not rows:   # make one: deliver a recent order now
        o = run(_q(Session, "select id, customer_id::text as cid, order_number from store.orders where status <> 'Cancelled' limit 1"))[0]
        run(_x(Session, "update store.orders set status='Delivered', delivered_at=now() where id=:id", id=o["id"]))
        run(_x(Session, "update store.order_items set final_sale=false where order_id=:id", id=o["id"]))
        item = run(_q(Session, "select id from store.order_items where order_id=:id limit 1", id=o["id"]))[0]
        return o["cid"], o["order_number"], item["id"]
    return rows[0]["cid"], rows[0]["order_number"], rows[0]["item_id"]


# ======================================================================== store data
@needs_pg
@case("TC-STO-01", M, "Store schema is created by the store's migrations and seeded",
      expected="26 categories, 69 products, 800+ variants; demo history flagged is_demo", type="Integration")
def test_seeded(store_db, actual):
    c = run(_q(store_db, """select (select count(*) from store.categories) cats, (select count(*) from store.products) products,
        (select count(*) from store.variants) variants, (select count(*) from store.orders where is_demo) demo_orders,
        (select count(*) from store.orders where not is_demo) real_orders"""))[0]
    actual(c)
    assert c["cats"] == 26 and c["products"] == 69 and c["variants"] > 800 and c["demo_orders"] > 200 and c["real_orders"] == 0


@needs_pg
@case("TC-STO-02", M, "A customer's order look-up returns only their own orders, newest first",
      expected="every order belongs to the customer; sorted by placed date", type="Integration")
def test_recent_orders(store_db, actual):
    from app.services import store_service as s
    cid = run(_q(store_db, "select customer_id::text as cid from store.orders group by customer_id order by count(*) desc limit 1"))[0]["cid"]
    orders = run(s.recent_orders(cid, limit=5))
    actual([(o["order_number"], o["status"]) for o in orders])
    assert orders and all(o["customer_id"] == cid or str(o["customer_id"]) == cid for o in orders)
    assert [o["placed_at"] for o in orders] == sorted([o["placed_at"] for o in orders], reverse=True)


@needs_pg
@case("TC-STO-03", M, "Another customer's order number can't be looked up (privacy)",
      input="customer A asks for customer B's order number", expected="None (not found)", type="Integration")
def test_order_privacy(store_db, actual):
    from app.services import store_service as s
    a, b = run(_q(store_db, "select distinct customer_id::text as cid from store.orders limit 2"))
    other = run(_q(store_db, "select order_number from store.orders where customer_id = cast(:c as uuid) limit 1", c=b["cid"]))[0]
    got = run(s.order_for_customer(a["cid"], other["order_number"]))
    own = run(s.recent_orders(b["cid"], 1))
    actual(f"A asking for {other['order_number']} -> {got}; B sees it -> {bool(own)}")
    assert got is None and own


@needs_pg
@case("TC-STO-04", M, "Product search finds the product, colour and size asked for", expected="right product first, wanted size/colour parsed",
      type="Integration")
@pytest.mark.parametrize("message,name,color,size", [
    ("Do you have the Classic Pullover Hoodie in M?", "Classic Pullover Hoodie", None, "M"),
    ("black slim fit jeans size 32", "Slim Fit Stretch Jeans", "Black", "32"),
    ("is the puffer jacket available in olive large", "Puffer Jacket", "Olive", "L"),
])
def test_product_search(message, name, color, size, store_db, actual):
    from app.services import store_service as s
    products, wanted = run(s.search_products(message))
    actual(f"first={products[0]['name'] if products else None}, wanted={wanted}")
    assert products and products[0]["name"] == name and wanted["color"] == color and wanted["size"] == size


@needs_pg
@case("TC-STO-05", M, "Unknown products return no match", input='"do you sell laptops?"', expected="no products", type="Integration")
def test_product_search_none(store_db, actual):
    from app.services import store_service as s
    products, _ = run(s.search_products("do you sell laptops?"))
    actual(products)
    assert products == []


@needs_pg
@case("TC-STO-06", M, "Stock facts given to AURA match the database", input="a variant set to 0 and one to 2",
      expected="facts list the sold-out size and 'only 2 left'", type="Integration")
def test_stock_facts(store_db, actual):
    from app.services import store_service as s
    pid = run(_q(store_db, "select id from store.products where name='Essential Crew Neck Tee'"))[0]["id"]
    run(_x(store_db, "update store.variants set stock=0 where product_id=:p and color='Black' and size='M'", p=pid))
    run(_x(store_db, "update store.variants set stock=2 where product_id=:p and color='Black' and size='L'", p=pid))
    products, wanted = run(s.search_products("Essential Crew Neck Tee in Black"))
    facts = s.product_facts(products[0], wanted)
    actual(facts)
    assert "sold out M" in facts and "L (only 2 left)" in facts


@needs_pg
@case("TC-STO-07", M, "Return from chat: created with a Return ID, order marked, timeline logged",
      expected="RET-YYYY-NNNNNN; source aura_chat; order status Return Requested; event by aura", type="Integration")
def test_create_return(store_db, actual):
    from app.services import store_service as s
    cid, number, item = _customer_with_returnable(store_db)
    r = run(s.create_return(cid, number, item, "Wrong size", "pickup"))
    row = run(_q(store_db, "select r.source, r.status, o.status as order_status from store.returns r join store.orders o on o.id=r.order_id where return_number=:n", n=r["returnNumber"]))[0]
    ev = run(_q(store_db, "select actor from store.order_events e join store.orders o on o.id=e.order_id where o.order_number=:n order by e.id desc limit 1", n=number))[0]
    actual(f"{r['returnNumber']} {row}, last event actor={ev['actor']}")
    assert re.fullmatch(r"RET-\d{4}-\d{6}", r["returnNumber"]) and row["source"] == "aura_chat"
    assert row["order_status"] == "Return Requested" and ev["actor"] == "aura"
    store_db.created = (cid, number, item)


@needs_pg
@case("TC-STO-08", M, "Return rules are enforced", expected="duplicate, final-sale, out-of-window and other customer's item are refused",
      type="Integration")
def test_return_rules(store_db, actual):
    from app.services import store_service as s
    cid, number, item = store_db.created
    msgs = {}
    for label, call in [
        ("duplicate", lambda: s.create_return(cid, number, item, "Wrong size", "pickup")),
        ("bad reason", lambda: s.create_return(cid, number, item, "Changed my mind", "pickup")),
    ]:
        with pytest.raises(ValueError) as e:
            run(call())
        msgs[label] = str(e.value)
    # final sale
    cid2, number2, item2 = _customer_with_returnable(store_db)
    run(_x(store_db, "update store.order_items set final_sale=true where id=:i", i=item2))
    with pytest.raises(ValueError) as e:
        run(s.create_return(cid2, number2, item2, "Wrong size", "pickup"))
    msgs["final sale"] = str(e.value)
    # outside the window
    run(_x(store_db, "update store.order_items set final_sale=false where id=:i", i=item2))
    run(_x(store_db, "update store.orders set delivered_at=now() - interval '10 days' where order_number=:n", n=number2))
    with pytest.raises(ValueError) as e:
        run(s.create_return(cid2, number2, item2, "Wrong size", "pickup"))
    msgs["10 days after delivery"] = str(e.value)
    # someone else's order
    other = run(_q(store_db, "select customer_id::text as cid from store.customers c join store.orders o on o.customer_id=c.id where c.id <> cast(:c as uuid) limit 1", c=cid2))[0]["cid"]
    with pytest.raises(ValueError) as e:
        run(s.create_return(other, number2, item2, "Wrong size", "pickup"))
    msgs["other customer's order"] = str(e.value)
    actual(msgs)
    assert "already" in msgs["duplicate"] and "final-sale" in msgs["final sale"]
    assert "7-day" in msgs["10 days after delivery"] and "couldn't find" in msgs["other customer's order"]


@needs_pg
@case("TC-STO-09", M, "Abandoned bag is detected once, then not nagged again for a day",
      expected="found -> mark reminded -> not found", type="Integration")
def test_abandoned_cart(store_db, actual):
    from app.services import store_service as s
    cart = run(_q(store_db, """select c.id::text as id, c.customer_id::text as cid from store.carts c
        where c.status='active' and c.customer_id is not null and exists (select 1 from store.cart_items ci where ci.cart_id=c.id) limit 1"""))[0]
    run(_x(store_db, "update store.carts set updated_at=now()-interval '3 hours', reminded_at=null where id=cast(:id as uuid)", id=cart["id"]))
    first = run(s.abandoned_cart(cart["cid"], None))
    run(s.mark_reminded(first[0]))
    second = run(s.abandoned_cart(cart["cid"], None))
    actual(f"first={first[0] if first else None} ({len(first[1]) if first else 0} lines), after reminder={second}")
    assert first and second is None


# ======================================================================== store tools
@case("TC-ROU-01", MT, "Order look-ups need a personal cue; policy questions don't trigger them", expected="True/False as listed")
@pytest.mark.parametrize("text,expected", [
    ("Where is my order?", True), ("has my parcel shipped", True), ("mera order kab aayega", True),
    ("order status ORD-2026-000010", True), ("How much is express delivery to Lahore?", False),
    ("Do you deliver to Gilgit?", False),
])
def test_order_routing(text, expected, actual):
    from app.services.store_tools import _ORDER, _ORDER_NO
    got = bool(_ORDER.search(text) or _ORDER_NO.search(text))
    actual(got)
    assert got is expected


@case("TC-ROU-02", MT, "'Start a return' vs 'how do returns work'", expected="True only when the customer wants to return now")
@pytest.mark.parametrize("text,expected", [
    ("I want to return my jeans", True), ("Return kaise karun?", True), ("can I return this hoodie", True),
    ("how do returns work", False), ("what is your return policy", False),
])
def test_return_routing(text, expected, actual):
    from app.services.store_tools import _RETURN_NOW
    got = bool(_RETURN_NOW.search(text))
    actual(got)
    assert got is expected


@case("TC-ROU-03", MT, "Short follow-ups reuse the previous question; complete short questions don't",
      expected="True for follow-ups only")
@pytest.mark.parametrize("text,expected", [("And what about express?", True), ("Karachi?", True),
                                           ("Do you have any discount codes?", False), ("How long do refunds take?", False)])
def test_follow_up(text, expected, actual):
    from app.services.rag_service import _is_follow_up
    got = _is_follow_up(text)
    actual(got)
    assert got is expected


@needs_pg
@case("TC-ROU-04", MT, "Signed-in 'where is my order' builds order facts, cards and a data-based reply",
      expected="tools=order_lookup, ≥1 order card, reply names the latest order", type="Integration")
def test_gather_order(store_db, actual):
    from app.services import store_tools
    cid = run(_q(store_db, "select customer_id::text as cid from store.orders order by placed_at desc limit 1"))[0]["cid"]
    latest = run(_q(store_db, "select order_number from store.orders where customer_id=cast(:c as uuid) order by placed_at desc limit 1", c=cid))[0]["order_number"]
    ctx = run(store_tools.gather("Where is my order?", cid, None))
    actual(f"tools={ctx.tools}, cards={[c['orderNumber'] for c in ctx.cards]}, reply={ctx.reply!r}")
    assert "order_lookup" in ctx.tools and ctx.cards and latest in ctx.reply


@needs_pg
@case("TC-ROU-05", MT, "Guests get sign-in guidance and no order data", input='guest: "where is my order ORD-2026-000001?"',
      expected="tools=guest_prompted, no cards, reply asks to sign in", type="Integration")
def test_gather_guest(store_db, actual):
    from app.services import store_tools
    ctx = run(store_tools.gather("where is my order ORD-2026-000001?", None, None))
    actual(f"tools={ctx.tools}, cards={ctx.cards}, reply={ctx.reply!r}")
    assert ctx.tools == ["guest_prompted"] and not ctx.cards and "sign in" in ctx.reply.lower()


@needs_pg
@case("TC-ROU-06", MT, "Policy questions get no store data (answered from the KB instead)", input='"How much is express delivery?"',
      expected="None", type="Integration")
def test_gather_policy(store_db, actual):
    from app.services import store_tools
    ctx = run(store_tools.gather("How much is express delivery?", None, None))
    actual(ctx)
    assert ctx is None


@needs_pg
@case("TC-ROU-07", MT, "Signed-in 'I want to return' offers a Return button per eligible item",
      expected="tools=return_options, actions with order number + item id", type="Integration")
def test_gather_return(store_db, actual):
    from app.services import store_tools
    cid, number, item = _customer_with_returnable(store_db)
    ctx = run(store_tools.gather("I want to return something", cid, None))
    actual(f"tools={ctx.tools}, actions={[(a['orderNumber'], a['itemId']) for a in ctx.actions]}")
    assert "return_options" in ctx.tools and any(a["orderNumber"] == number and a["itemId"] == item for a in ctx.actions)


# ======================================================================== store admin
@needs_pg
@case("TC-SAD-01", MA, "Store overview separates real from demo data", input="overview(real_only=False/True)",
      expected="all data has orders; real-only shows 0 (test DB has only demo history)", type="Integration")
def test_overview(store_db, actual):
    from app.routers import store_admin
    all_ = run(store_admin.overview(days=90, real_only=False))
    real = run(store_admin.overview(days=90, real_only=True))
    actual(f"all: orders={all_['kpis']['orders']} revenue={all_['kpis']['revenue']} funnel={all_['funnel']}; "
           f"real-only: orders={real['kpis']['orders']}")
    assert all_["kpis"]["orders"] > 200 and all_["funnel"]["viewed"] >= all_["funnel"]["purchased"] > 0
    assert real["kpis"]["orders"] == 0 and real["funnel"]["purchased"] == 0


@needs_pg
@case("TC-SAD-02", MA, "Order status changes follow the fulfilment flow", expected="Pending→Confirmed ok; Pending→Delivered refused (400); "
      "Dispatched assigns courier + tracking", type="Integration")
def test_order_flow(store_db, actual):
    from fastapi import HTTPException
    from app.models.user import Admin
    from app.routers import store_admin
    admin = Admin(username="tester")
    number = run(_q(store_db, "select order_number from store.orders where status='Pending' limit 1"))[0]["order_number"]
    with pytest.raises(HTTPException) as e:
        run(store_admin.update_order(number, store_admin.StatusChange(status="Delivered"), admin))
    steps = []
    for st in ("Confirmed", "Processing", "Dispatched"):
        d = run(store_admin.update_order(number, store_admin.StatusChange(status=st), admin))
        steps.append(d["order"]["status"])
    o = d["order"]
    actual(f"skip -> {e.value.status_code}; steps={steps}; courier={o['courier']} tracking={o['tracking_number']}")
    assert e.value.status_code == 400 and steps == ["Confirmed", "Processing", "Dispatched"]
    assert o["courier"] and o["tracking_number"]


@needs_pg
@case("TC-SAD-03", MA, "Cancelling an order puts the stock back", expected="variant stock increases by the item quantity",
      type="Integration")
def test_cancel_restock(store_db, actual):
    from app.models.user import Admin
    from app.routers import store_admin
    row = run(_q(store_db, """select o.order_number, oi.variant_id, oi.quantity from store.orders o join store.order_items oi on oi.order_id=o.id
        where o.status='Pending' limit 1"""))[0]
    before = run(_q(store_db, "select stock from store.variants where id=:v", v=row["variant_id"]))[0]["stock"]
    run(store_admin.update_order(row["order_number"], store_admin.StatusChange(status="Cancelled"), Admin(username="tester")))
    after = run(_q(store_db, "select stock from store.variants where id=:v", v=row["variant_id"]))[0]["stock"]
    actual(f"stock {before} -> {after} (qty {row['quantity']})")
    assert after == before + row["quantity"]


# ======================================================================== KB vs store
def _kb_text() -> str:
    return "\n".join(open(os.path.join(KB, f), encoding="utf-8").read() for f in sorted(os.listdir(KB)) if f.endswith(".txt"))


def _policy() -> str:
    return open(os.path.join(STORE, "lib", "policy.ts"), encoding="utf-8").read()


@case("TC-KB-01", MK, "Fees, thresholds and windows in the KB match the store's code",
      expected="Rs. 200 / 2,000 / 500 / 800 / 50,000, 7 days, 2 hours in both")
def test_kb_numbers(actual):
    kb, pol = _kb_text(), _policy()
    checks = {
        "standard fee 200": ("fee: 200" in pol, "Rs. 200" in kb),
        "free above 2000": ("freeAbove: 2000" in pol, "Rs. 2,000" in kb),
        "express 500": ("fee: 500" in pol, "Rs. 500" in kb),
        "same-day 800": ("fee: 800" in pol, "Rs. 800" in kb),
        "COD limit 50000": ("COD_LIMIT = 50000" in pol, "Rs. 50,000" in kb),
        "return window 7 days": ("RETURN_WINDOW_DAYS = 7" in pol, "within 7 days of delivery" in kb),
        "cancel window 2 hours": ("CANCEL_WINDOW_HOURS = 2" in pol, "within 2 hours" in kb),
    }
    actual({k: v for k, v in checks.items()})
    assert all(a and b for a, b in checks.values())


@case("TC-KB-02", MK, "The KB doesn't describe features the store doesn't have",
      expected="no Premium membership, BNPL instalment plans, loyalty programme or electronics warranty sections")
def test_kb_no_phantom_features(actual):
    kb = _kb_text().lower()
    found = [w for w in ("premium member", "rs. 299", "loyalty points can", "warranty card", "air conditioner", "bnpl at checkout")
             if w in kb]
    actual(found or "none")
    assert not found


@case("TC-KB-03", MK, "Return reasons offered by AURA and by the store are the same list", expected="identical lists")
def test_return_reasons(actual):
    from app.services.store_service import RETURN_REASONS
    pol = _policy()
    store_list = re.findall(r'"([^"]+)"', re.search(r"RETURN_REASONS = \[(.*?)\]", pol, re.S).group(1))
    actual(f"AURA={RETURN_REASONS}; store={store_list}")
    assert RETURN_REASONS == store_list


@needs_pg
@case("TC-STO-10", M, "A colour request only shows products that come in that colour",
      input='"puffer jacket in olive, size L"', expected="every returned product has an Olive variant")
def test_color_filter(store_db, actual):
    from app.services import store_service as s
    products, wanted = run(s.search_products("Do you have the puffer jacket in olive, size L?"))
    actual([(p["name"], sorted({v["color"] for v in p["variants"]})) for p in products])
    assert products and wanted["color"] == "Olive"
    assert all(any(v["color"] == "Olive" for v in p["variants"]) for p in products)
