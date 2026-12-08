"""AURA Wear store data for AURA (Postgres schema "store", shared with the Next.js store).

AURA reads a signed-in customer's own orders, cart and returns, searches the catalogue for stock,
and can create a return request (the only write), using the same eligibility rules as the store:
delivered, within 7 days, not final sale, not already returned.
Every order query is filtered by the customer id from the store's signed token, never by text the
customer typed, so nobody can read another customer's order by guessing its number.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.config import settings
from app.database import AsyncSessionLocal, store_enabled

logger = logging.getLogger(__name__)

RETURN_WINDOW_DAYS = 7
RETURN_REASONS = ["Wrong size", "Damaged or defective", "Not as described", "Wrong item received", "Incomplete order"]
PKT = timezone(timedelta(hours=5))


def money(n: int) -> str:
    return f"Rs. {n:,}"


def when(dt: datetime | None) -> str:
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(PKT).strftime("%d %b %Y")


def store_link(path: str) -> str:
    return settings.STORE_URL.rstrip("/") + path


async def _rows(sql: str, **params) -> list[dict]:
    async with AsyncSessionLocal() as db:
        result = await db.execute(text(sql), params)
        return [dict(r._mapping) for r in result]


# ---------------------------------------------------------------- customer & orders
async def customer(customer_id: str) -> dict | None:
    rows = await _rows("select id, name, email, city, is_demo from store.customers where id = cast(:id as uuid)", id=customer_id)
    return rows[0] if rows else None


async def _with_items(orders: list[dict]) -> list[dict]:
    if not orders:
        return orders
    ids = [o["id"] for o in orders]
    items = await _rows(
        "select id, order_id, product_name, color, size, quantity, unit_price, final_sale "
        "from store.order_items where order_id = any(:ids) order by id", ids=ids)
    rets = await _rows(
        "select order_item_id, return_number, status, created_at from store.returns where order_id = any(:ids)", ids=ids)
    for o in orders:
        o["items"] = [i for i in items if i["order_id"] == o["id"]]
        o["returns"] = [r for r in rets if any(i["id"] == r["order_item_id"] for i in o["items"])]
    return orders


_ORDER_COLS = ("id, order_number, status, placed_at, delivered_at, total, shipping_method, courier, tracking_number, "
               "city, customer_id, is_demo")


async def recent_orders(customer_id: str, limit: int = 3) -> list[dict]:
    return await _with_items(await _rows(
        f"select {_ORDER_COLS} from store.orders where customer_id = cast(:cid as uuid) "
        "order by placed_at desc limit :lim", cid=customer_id, lim=limit))


async def order_for_customer(customer_id: str, order_number: str) -> dict | None:
    rows = await _with_items(await _rows(
        f"select {_ORDER_COLS} from store.orders where customer_id = cast(:cid as uuid) and upper(order_number) = upper(:n)",
        cid=customer_id, n=order_number))
    return rows[0] if rows else None


def order_card(o: dict) -> dict:
    return {
        "kind": "order", "orderNumber": o["order_number"], "status": o["status"], "placedAt": when(o["placed_at"]),
        "total": money(o["total"]),
        "items": [f"{i['product_name']} ({i['color']}, {i['size']}) ×{i['quantity']}" for i in o["items"]],
        "tracking": f"{o['courier']} {o['tracking_number']}" if o.get("tracking_number") else None,
        "url": store_link(f"/account/orders/{o['order_number']}"),
    }


def order_facts(o: dict) -> str:
    """One order as plain facts for the LLM prompt."""
    items = "; ".join(f"{i['product_name']} {i['color']} size {i['size']} x{i['quantity']}" for i in o["items"])
    parts = [f"Order {o['order_number']}: status {o['status']}, placed {when(o['placed_at'])}, total {money(o['total'])}, "
             f"delivery method {o['shipping_method'].replace('_', '-')}, items: {items}."]
    if o.get("tracking_number"):
        parts.append(f"Courier {o['courier']}, tracking number {o['tracking_number']}.")
    if o.get("delivered_at"):
        deadline = o["delivered_at"] + timedelta(days=RETURN_WINDOW_DAYS)
        parts.append(f"Delivered {when(o['delivered_at'])}; return window until {when(deadline)}.")
    for r in o.get("returns", []):
        parts.append(f"Return {r['return_number']} is '{r['status']}'.")
    return " ".join(parts)


# ---------------------------------------------------------------- returns
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def returnable(o: dict) -> list[dict]:
    delivered = _aware(o.get("delivered_at"))
    if o["status"] not in ("Delivered", "Return Requested") or not delivered:
        return []
    if delivered + timedelta(days=RETURN_WINDOW_DAYS) < _now():
        return []
    taken = {r["order_item_id"] for r in o.get("returns", [])}
    return [i for i in o["items"] if not i["final_sale"] and i["id"] not in taken]


async def returnable_items(customer_id: str) -> list[tuple[dict, dict]]:
    orders = await recent_orders(customer_id, limit=10)
    return [(o, i) for o in orders for i in returnable(o)]


async def create_return(customer_id: str, order_number: str, item_id: int, reason: str, method: str) -> dict:
    """Create a return for the customer's own item. Raises ValueError with a customer-facing reason."""
    if reason not in RETURN_REASONS:
        raise ValueError("Please choose a reason for the return.")
    method = "dropoff" if method == "dropoff" else "pickup"
    o = await order_for_customer(customer_id, order_number)
    if not o:
        raise ValueError("I couldn't find that order on your account.")
    item = next((i for i in o["items"] if i["id"] == item_id), None)
    if not item:
        raise ValueError("That item isn't part of this order.")
    if item not in returnable(o):
        if item["final_sale"]:
            raise ValueError(f"{item['product_name']} is a final-sale item, so it can't be returned.")
        if any(r["order_item_id"] == item_id for r in o["returns"]):
            raise ValueError("A return for this item has already been requested.")
        raise ValueError("This item is outside the 7-day return window or hasn't been delivered yet.")

    async with AsyncSessionLocal() as db:
        async with db.begin():
            year = _now().year
            seq = (await db.execute(text(
                "insert into store.sequences (name, value) values (:n, 1) on conflict (name) do update "
                "set value = store.sequences.value + 1 returning value"), {"n": f"return-{year}"})).scalar_one()
            number = f"RET-{year}-{seq:06d}"
            await db.execute(text(
                "insert into store.returns (return_number, order_id, order_item_id, customer_id, quantity, reason, "
                "method, status, source, is_demo) values (:num, :oid, :iid, cast(:cid as uuid), :qty, :reason, :method, "
                "'Return Requested', 'aura_chat', :demo)"),
                {"num": number, "oid": o["id"], "iid": item_id, "cid": customer_id, "qty": item["quantity"],
                 "reason": reason, "method": method, "demo": o["is_demo"]})
            await db.execute(text("update store.orders set status = 'Return Requested', updated_at = now() where id = :id"),
                             {"id": o["id"]})
            await db.execute(text(
                "insert into store.order_events (order_id, status, note, actor) values (:id, 'Return Requested', :note, 'aura')"),
                {"id": o["id"], "note": f"{number}: {item['product_name']} ({reason}), requested in chat with AURA"})
    return {"returnNumber": number, "item": item["product_name"], "orderNumber": o["order_number"], "method": method}


# ---------------------------------------------------------------- catalogue
_SIZES = re.compile(r"\b(xxl|xs|xl|s|m|l|small|medium|large|2[4-9]|3[0-6]|\d{1,2}-\d{1,2}y|1[2-5]y)\b", re.I)
_SIZE_WORDS = {"small": "S", "medium": "M", "large": "L"}
_STOP = set("""a an the do you have any is are in of for my me i it this that what which how much does there size
sizes colour color available stock price cost want need get show please can could with and or to on your yours
kya hai ka ki ke mein milega chahiye""".split())
_SYNONYMS = {"tshirt": "tee", "t-shirt": "tee", "tees": "tee", "shirts": "shirt", "hoodies": "hoodie", "hoody": "hoodie",
             "jean": "jeans", "denim": "jeans", "trouser": "trousers", "pants": "trousers", "jogger": "joggers",
             "jackets": "jacket", "dresses": "dress", "skirts": "skirt", "polos": "polo", "caps": "cap", "hat": "cap",
             "bags": "bag", "sweater": "sweatshirt", "jumper": "sweatshirt", "short": "shorts", "belts": "belt",
             "sock": "socks", "puffer": "puffer", "coat": "jacket"}


async def search_products(message: str, limit: int = 3) -> tuple[list[dict], dict]:
    """Products matching the words in a message, with stock per colour/size. Returns (products, wanted)."""
    lower = message.lower()
    colors = [r["color"] for r in await _rows("select distinct color from store.variants")]
    wanted_color = next((c for c in sorted(colors, key=len, reverse=True) if c.lower() in lower), None)
    size_match = _SIZES.search(lower.replace(wanted_color.lower(), "") if wanted_color else lower)
    wanted_size = None
    if size_match:
        raw = size_match.group(1)
        wanted_size = _SIZE_WORDS.get(raw.lower(), raw.upper())
    words = [_SYNONYMS.get(w, w) for w in re.findall(r"[a-z][a-z-]+", lower)]
    words = [w for w in words if w not in _STOP and len(w) > 2 and (not wanted_color or w not in wanted_color.lower())]
    if not words:
        return [], {"color": wanted_color, "size": wanted_size}
    clauses = " + ".join(
        f"(case when lower(p.name) like :w{i} then 3 else 0 end + case when lower(c.name) like :w{i} "
        f"or p.garment like :w{i} or p.department = :x{i} then 1 else 0 end)" for i in range(len(words)))
    params = {f"w{i}": f"%{w}%" for i, w in enumerate(words)} | {f"x{i}": w for i, w in enumerate(words)}
    products = await _rows(
        f"select p.id, p.slug, p.name, p.price, p.compare_at_price, p.final_sale, c.name as category, ({clauses}) as score "
        "from store.products p join store.categories c on c.id = p.category_id where p.is_active "
        f"and ({clauses}) > 0 order by score desc, p.id limit :lim", lim=limit, **params)
    if not products:
        return [], {"color": wanted_color, "size": wanted_size}
    variants = await _rows("select product_id, color, size, stock from store.variants where product_id = any(:ids) order by id",
                           ids=[p["id"] for p in products])
    for p in products:
        p["variants"] = [v for v in variants if v["product_id"] == p["id"]]
    # Asked for a colour: keep only products that come in it (if any do), so a card never shows a
    # colour the product doesn't have.
    if wanted_color:
        in_color = [p for p in products if any(v["color"] == wanted_color for v in p["variants"])]
        products = in_color or products
        if not in_color:
            wanted_color = None
    return products, {"color": wanted_color, "size": wanted_size}


def product_facts(p: dict, wanted: dict) -> str:
    vs = p["variants"]
    colors = sorted({v["color"] for v in vs})
    price = money(p["price"]) + (f" (on sale from {money(p['compare_at_price'])})" if p["compare_at_price"] else "")
    lines = [f"{p['name']} ({p['category']}), {price}. Colours: {', '.join(colors)}."]
    for color in ([wanted["color"]] if wanted.get("color") in colors else colors):
        sizes = [f"{v['size']}" + (f" (only {v['stock']} left)" if 0 < v["stock"] <= 4 else "")
                 for v in vs if v["color"] == color and v["stock"] > 0]
        sold_out = [v["size"] for v in vs if v["color"] == color and v["stock"] == 0]
        lines.append(f"{color}: in stock {', '.join(sizes) or 'none'}" + (f"; sold out {', '.join(sold_out)}" if sold_out else "") + ".")
    if wanted.get("size"):
        hit = [v for v in vs if v["size"] == wanted["size"] and (not wanted.get("color") or v["color"] == wanted["color"])]
        if hit:
            lines.append(f"Size {wanted['size']}: " + ", ".join(
                f"{v['color']} {'in stock' if v['stock'] > 0 else 'sold out'}" for v in hit) + ".")
    if p["final_sale"]:
        lines.append("Final sale (not returnable).")
    lines.append(f"Link: /product/{p['slug']}")
    return " ".join(lines)


def product_card(p: dict, wanted: dict) -> dict:
    vs = [v for v in p["variants"] if not wanted.get("color") or v["color"] == wanted["color"]] or p["variants"]
    sizes = list(dict.fromkeys(v["size"] for v in vs if v["stock"] > 0))
    return {
        "kind": "product", "name": p["name"], "price": money(p["price"]), "url": store_link(f"/product/{p['slug']}"),
        "colors": [wanted["color"]] if wanted.get("color") else sorted({v["color"] for v in p["variants"]}),
        "sizes": sizes, "soldOut": not sizes,
    }


# ---------------------------------------------------------------- cart
async def cart_lines(cart_id: str) -> list[dict]:
    return await _rows(
        "select p.name, p.price, v.color, v.size, v.stock, ci.quantity from store.cart_items ci "
        "join store.variants v on v.id = ci.variant_id join store.products p on p.id = v.product_id "
        "join store.carts c on c.id = ci.cart_id where ci.cart_id = cast(:id as uuid) and c.status = 'active' order by ci.id",
        id=cart_id)


def cart_card(lines: list[dict]) -> dict:
    return {
        "kind": "cart", "items": [f"{l['name']} ({l['color']}, {l['size']}) ×{l['quantity']}" for l in lines],
        "subtotal": money(sum(l["price"] * l["quantity"] for l in lines)), "url": store_link("/cart"),
    }


async def abandoned_cart(customer_id: str | None, cart_id: str | None) -> tuple[str, list[dict]] | None:
    """An active cart with items, left alone for a while and not already mentioned in the last day."""
    cutoff = _now() - timedelta(minutes=settings.ABANDONED_CART_MINUTES)
    remind_cutoff = _now() - timedelta(hours=24)
    rows = await _rows(
        "select c.id::text as id from store.carts c where c.status = 'active' and c.updated_at < :cutoff "
        "and (c.reminded_at is null or c.reminded_at < :rc) and exists (select 1 from store.cart_items ci where ci.cart_id = c.id) "
        "and (c.customer_id = cast(:cid as uuid) or c.id = cast(:cart as uuid)) order by c.updated_at desc limit 1",
        cutoff=cutoff, rc=remind_cutoff, cid=customer_id, cart=cart_id)
    if not rows:
        return None
    lines = await cart_lines(rows[0]["id"])
    return (rows[0]["id"], lines) if lines else None


async def mark_reminded(cart_id: str) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(text("update store.carts set reminded_at = now() where id = cast(:id as uuid)"), {"id": cart_id})
        await db.commit()


def available() -> bool:
    return store_enabled()
