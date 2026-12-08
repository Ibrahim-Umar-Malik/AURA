"""AURA Wear store management + analytics for the admin dashboard (Postgres only).

Every analytics endpoint takes real_only=true to exclude seeded demo rows (is_demo), so numbers
reported as "real" come only from actual visitors.
"""
import asyncio
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.auth.deps import require_admin
from app.database import AsyncSessionLocal, read_rows, store_enabled
from app.models.user import Admin

router = APIRouter(prefix="/api/store", tags=["Store"], dependencies=[Depends(require_admin)])

FLOW = ["Pending", "Confirmed", "Processing", "Dispatched", "Out for Delivery", "Delivered"]
RETURN_FLOW = ["Return Requested", "Pickup Scheduled", "In Transit", "Received at Warehouse", "Inspection Complete",
               "Refund Initiated", "Refund Completed", "Rejected"]
COURIERS = ["TCS", "Leopards", "M&P", "PostEx"]


def _need_store():
    if not store_enabled():
        raise HTTPException(503, "Store features need the Postgres database (DATABASE_URL)")


async def _q(sql: str, **p) -> list[dict]:
    return await read_rows(sql, bind=AsyncSessionLocal.kw.get("bind"), **p)     # one round trip (autocommit read)


def _demo(alias: str, real_only: bool) -> str:
    return f" and not {alias}.is_demo" if real_only else ""


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


# ---------------------------------------------------------------- overview
@router.get("/overview")
async def overview(days: int = Query(30, ge=1, le=365), real_only: bool = False):
    _need_store()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    d = lambda a: _demo(a, real_only)
    k = (_q(f"""
        select count(*) as orders,
               coalesce(sum(total) filter (where status <> 'Cancelled'), 0) as revenue,
               count(*) filter (where status = 'Cancelled') as cancelled,
               count(*) filter (where status = 'Delivered') as delivered,
               count(distinct coalesce(customer_id::text, email)) as buyers
        from store.orders o where placed_at >= :since {d('o')}""", since=since))
    carts = (_q(f"""
        select count(*) filter (where status = 'converted') as converted,
               count(*) filter (where status = 'active' and updated_at < now() - interval '1 hour'
                                and exists (select 1 from store.cart_items ci where ci.cart_id = c.id)) as abandoned
        from store.carts c where created_at >= :since {d('c')}""", since=since))
    funnel = (_q(f"""
        select count(distinct visitor_id) filter (where type = 'product_view') as viewed,
               count(distinct visitor_id) filter (where type = 'add_to_cart') as added,
               count(distinct visitor_id) filter (where type = 'checkout_start') as checkout,
               count(distinct visitor_id) filter (where type = 'purchase') as purchased
        from store.events e where created_at >= :since {d('e')}""", since=since))
    rets = (_q(f"""select count(*) as returns, count(*) filter (where source = 'aura_chat') as via_aura
        from store.returns r where created_at >= :since {d('r')}""", since=since))
    new_customers = (_q(f"select count(*) as n from store.customers c where created_at >= :since {d('c')}",
                              since=since))
    by_status = _q(f"""select status, count(*) as count from store.orders o
        where placed_at >= :since {d('o')} group by status order by count desc""", since=since)
    daily = _q(f"""select to_char(date_trunc('day', placed_at at time zone 'Asia/Karachi'), 'YYYY-MM-DD') as date,
               count(*) as orders, coalesce(sum(total) filter (where status <> 'Cancelled'), 0) as revenue
        from store.orders o where placed_at >= :since {d('o')} group by 1 order by 1""", since=since)
    top = _q(f"""select oi.product_name as name, sum(oi.quantity) as units, sum(oi.quantity * oi.unit_price) as revenue
        from store.order_items oi join store.orders o on o.id = oi.order_id
        where o.placed_at >= :since and o.status <> 'Cancelled' {d('o')}
        group by oi.product_name order by units desc limit 8""", since=since)

    # AURA's part: chats from the store widget and what they did
    conv_demo = ' and not c."isDemo"' if real_only else ""
    aura = (_q(f"""
        select count(*) as chats,
               count(*) filter (where cu."storeCustomerId" is not null) as signed_in_chats,
               count(*) filter (where c."storeActions" like '%order_lookup%') as order_lookups,
               count(*) filter (where c."storeActions" like '%product_search%') as product_searches,
               count(*) filter (where c."storeActions" like '%return_created%') as returns_created,
               count(*) filter (where c."storeActions" like '%cart_nudge%') as cart_nudges,
               count(*) filter (where c.status in ('ESCALATED', 'FLAGGED')) as escalated
        from conversation c join customer cu on cu."customerID" = c."customerID"
        where c.source = 'store' and c."startTime" >= :since_naive {conv_demo}""",
        since_naive=since.replace(tzinfo=None)))
    assisted = (_q(f"""
        select count(distinct o.id) as n from store.orders o
        join customer cu on cu."storeCustomerId" = o.customer_id::text
        join conversation c on c."customerID" = cu."customerID" and c.source = 'store'
        where o.placed_at >= :since and c."startTime" between (o.placed_at at time zone 'UTC') - interval '24 hours'
              and (o.placed_at at time zone 'UTC') {d('o')}""", since=since))

    # All eleven queries at once: the database can be ~0.5 s away, so never one after another.
    k, carts, funnel, rets, new_customers, by_status, daily, top, aura, assisted = await asyncio.gather(
        k, carts, funnel, rets, new_customers, by_status, daily, top, aura, assisted)
    k, carts, funnel, rets, aura = k[0], carts[0], funnel[0], rets[0], aura[0]
    new_customers, assisted = new_customers[0]["n"], assisted[0]["n"]

    orders, revenue = k["orders"], k["revenue"]
    carts_total = (carts["converted"] or 0) + (carts["abandoned"] or 0)
    return {
        "days": days, "realOnly": real_only,
        "kpis": {
            "orders": orders, "revenue": revenue, "aov": round(revenue / max(orders - k["cancelled"], 1)),
            "buyers": k["buyers"], "newCustomers": new_customers, "cancelled": k["cancelled"], "delivered": k["delivered"],
            "conversionRate": round(funnel["purchased"] / funnel["viewed"] * 100, 1) if funnel["viewed"] else 0.0,
            "abandonedCarts": carts["abandoned"] or 0,
            "abandonmentRate": round((carts["abandoned"] or 0) / carts_total * 100, 1) if carts_total else 0.0,
            "returns": rets["returns"], "returnsViaAura": rets["via_aura"],
            "returnRate": round(rets["returns"] / max(k["delivered"], 1) * 100, 1),
        },
        "funnel": funnel, "byStatus": by_status, "daily": daily, "topProducts": top,
        "aura": {**aura, "assistedOrders": assisted},
    }


# ---------------------------------------------------------------- orders
@router.get("/orders")
async def list_orders(status: str | None = None, q: str | None = None, real_only: bool = False,
                      page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100)):
    _need_store()
    where = ["true"]
    params: dict = {"lim": page_size, "off": (page - 1) * page_size}
    if status:
        where.append("o.status = :status")
        params["status"] = status
    if q:
        where.append("(o.order_number ilike :q or o.name ilike :q or o.email ilike :q or o.phone ilike :q)")
        params["q"] = f"%{q.strip()}%"
    if real_only:
        where.append("not o.is_demo")
    rows = _q(f"""select o.order_number, o.name, o.email, o.city, o.status, o.total, o.shipping_method, o.placed_at,
               o.is_demo, (select count(*) from store.order_items oi where oi.order_id = o.id) as items
        from store.orders o where {' and '.join(where)} order by o.placed_at desc limit :lim offset :off""", **params)
    total = _q(f"select count(*) as n from store.orders o where {' and '.join(where)}",
               **{k: v for k, v in params.items() if k not in ('lim', 'off')})
    rows, total = await asyncio.gather(rows, total)
    total = total[0]["n"]
    return {"total": total, "orders": [{**r, "placed_at": _iso(r["placed_at"])} for r in rows]}


@router.get("/orders/{order_number}")
async def order_detail(order_number: str):
    _need_store()
    rows = await _q("select * from store.orders where order_number = :n", n=order_number)
    if not rows:
        raise HTTPException(404, "Order not found")
    o = rows[0]
    items, events, returns = await asyncio.gather(
        _q("select * from store.order_items where order_id = :id order by id", id=o["id"]),
        _q("select status, note, actor, created_at from store.order_events where order_id = :id order by created_at", id=o["id"]),
        _q("select return_number, order_item_id, reason, method, status, source, created_at from store.returns where order_id = :id", id=o["id"]))
    return {
        "order": {k: _iso(v) for k, v in o.items() if k not in ("cart_id",)},
        "items": items, "events": [{**e, "created_at": _iso(e["created_at"])} for e in events],
        "returns": [{**r, "created_at": _iso(r["created_at"])} for r in returns],
        "nextStatuses": _next_statuses(o["status"]),
    }


def _next_statuses(status: str) -> list[str]:
    if status in FLOW and status != "Delivered":
        nxt = [FLOW[FLOW.index(status) + 1]]
        if status in ("Pending", "Confirmed", "Processing"):
            nxt.append("Cancelled")
        return nxt
    return []


class StatusChange(BaseModel):
    status: str
    courier: str | None = None
    tracking_number: str | None = None


@router.patch("/orders/{order_number}")
async def update_order(order_number: str, body: StatusChange, admin: Admin = Depends(require_admin)):
    """Move an order along its fulfilment flow (simulates the warehouse and courier)."""
    _need_store()
    rows = await _q("select id, status from store.orders where order_number = :n", n=order_number)
    if not rows:
        raise HTTPException(404, "Order not found")
    o = rows[0]
    if body.status not in _next_statuses(o["status"]):
        raise HTTPException(400, f"Can't move an order from {o['status']} to {body.status}")
    sets = ["status = :status", "updated_at = now()"]
    params = {"status": body.status, "id": o["id"]}
    note = None
    if body.status == "Dispatched":
        import random
        params["courier"] = body.courier or random.choice(COURIERS)
        params["tracking"] = body.tracking_number or str(random.randint(100000000, 999999999))
        sets += ["courier = :courier", "tracking_number = :tracking"]
        note = f"Handed to {params['courier']}, tracking {params['tracking']}"
    elif body.status == "Delivered":
        sets.append("delivered_at = now()")
    elif body.status == "Cancelled":
        sets.append("cancelled_at = now()")
    async with AsyncSessionLocal() as db:
        async with db.begin():
            await db.execute(text(f"update store.orders set {', '.join(sets)} where id = :id"), params)
            await db.execute(text("insert into store.order_events (order_id, status, note, actor) values (:id, :s, :note, :actor)"),
                             {"id": o["id"], "s": body.status, "note": note, "actor": f"admin:{admin.username}"})
            if body.status == "Cancelled":   # put the stock back
                await db.execute(text("""update store.variants v set stock = v.stock + oi.quantity
                    from store.order_items oi where oi.order_id = :id and oi.variant_id = v.id"""), {"id": o["id"]})
    return await order_detail(order_number)


# ---------------------------------------------------------------- returns, carts, stock
@router.get("/returns")
async def list_returns(real_only: bool = False, status: str | None = None):
    _need_store()
    where = (" and not r.is_demo" if real_only else "") + (" and r.status = :s" if status else "")
    rows = await _q(f"""select r.return_number, r.status, r.reason, r.method, r.source, r.created_at, r.is_demo,
               o.order_number, o.name, oi.product_name, oi.color, oi.size
        from store.returns r join store.orders o on o.id = r.order_id join store.order_items oi on oi.id = r.order_item_id
        where true {where} order by r.created_at desc limit 200""", **({"s": status} if status else {}))
    return [{**r, "created_at": _iso(r["created_at"]), "next": _next_return(r["status"])} for r in rows]


def _next_return(status: str) -> list[str]:
    if status in ("Refund Completed", "Rejected"):
        return []
    i = RETURN_FLOW.index(status) if status in RETURN_FLOW else 0
    nxt = [RETURN_FLOW[i + 1]] if i + 1 < len(RETURN_FLOW) - 1 else []
    if status == "Inspection Complete":
        nxt.append("Rejected")
    return nxt


@router.patch("/returns/{return_number}")
async def update_return(return_number: str, body: StatusChange):
    _need_store()
    rows = await _q("select status from store.returns where return_number = :n", n=return_number)
    if not rows:
        raise HTTPException(404, "Return not found")
    if body.status not in _next_return(rows[0]["status"]):
        raise HTTPException(400, f"Can't move a return from {rows[0]['status']} to {body.status}")
    async with AsyncSessionLocal() as db:
        await db.execute(text("update store.returns set status = :s, updated_at = now() where return_number = :n"),
                         {"s": body.status, "n": return_number})
        await db.commit()
    return {"return_number": return_number, "status": body.status, "next": _next_return(body.status)}


@router.get("/carts/abandoned")
async def abandoned_carts(real_only: bool = False):
    _need_store()
    rows = await _q(f"""select c.id::text as id, c.updated_at, c.reminded_at, c.is_demo, cu.name, cu.email,
               count(ci.id) as lines, sum(ci.quantity * p.price) as value,
               string_agg(p.name || ' (' || v.size || ')', ', ') as items
        from store.carts c left join store.customers cu on cu.id = c.customer_id
        join store.cart_items ci on ci.cart_id = c.id join store.variants v on v.id = ci.variant_id
        join store.products p on p.id = v.product_id
        where c.status = 'active' and c.updated_at < now() - interval '1 hour' {_demo('c', real_only)}
        group by c.id, cu.name, cu.email order by c.updated_at desc limit 200""")
    return [{**r, "updated_at": _iso(r["updated_at"]), "reminded_at": _iso(r["reminded_at"])} for r in rows]


@router.get("/products/low-stock")
async def low_stock(threshold: int = 3):
    _need_store()
    return await _q("""select p.name, v.sku, v.color, v.size, v.stock from store.variants v
        join store.products p on p.id = v.product_id where v.stock <= :t order by v.stock, p.name limit 100""", t=threshold)
