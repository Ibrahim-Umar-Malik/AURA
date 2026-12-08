"""Decide which live store data a message needs and package it for the reply.

For a customer message in the AURA Wear widget this returns:
    facts    plain-text facts for the LLM prompt (orders, stock, cart, returns)
    cards    order / product / cart cards the widget renders under the reply
    actions  "Return this item" buttons for eligible items (the customer confirms in the widget)
    reply    a complete answer built from the data, used when the LLM is offline
    tools    which tools ran (stored on the conversation for analytics)
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from app.services import store_service as store

logger = logging.getLogger(__name__)

_ORDER_NO = re.compile(r"\bORD-\d{4}-\d{3,}\b", re.I)
# Order look-ups need a personal cue: "how much is express delivery?" is a policy question.
_ORDER = re.compile(
    r"\b(my|mera|meri|mere|our)\s+(\w+\s+)?(orders?|parcel|package|delivery|shipment|courier|tracking)\b"
    r"|\bwhere('?s| is| are)\s+(my|mera|the)\b|\b(track|tracking)\s+(my|an|the|this)?\s*(order|parcel|package)\b"
    r"|\border\s+(status|number|kahan|kab)\b"
    r"|\b(has|did|when will|when does)\s+(my|it|the order)\b.{0,25}\b(ship|arriv|deliver|come|dispatch)"
    r"|\bkab (tak )?(aa?ye?g[ai]|milega|ayega|pohanche?ga)\b|\bkahan hai\b", re.I)
_RETURN = re.compile(r"\b(return\w*|refund\w*|exchange|wapis|wapas)\b", re.I)
_RETURN_NOW = re.compile(
    r"\b(want|wanna|need|would like|like to|start|initiate|begin|how (do|can) i|can i|karna|karni|krna|krni|"
    r"chahta|chahti|kaise|kaisay|kese|karun|krun|karoon)\b"
    r"|\breturn (my|the|this|these|it|an?)\b", re.I)
_CART = re.compile(r"\b(cart|my bag|basket|checkout|left in (my )?(bag|cart))\b", re.I)
_PRODUCT = re.compile(
    r"\b(do you (have|sell|stock)|have you got|available|in stock|out of stock|stock|sizes?|colou?rs?|price|how much|"
    r"kitne ka|milega|restock)\b", re.I)
_GARMENTS = re.compile(
    r"\b(tees?|t-?shirts?|shirts?|polos?|hoodies?|sweatshirts?|jackets?|puffer|bomber|jeans|denim|trousers|chinos?|"
    r"cargo|joggers?|shorts|dress(es)?|skirts?|tops?|blouse|tank|caps?|bags?|backpack|tote|socks|belts?)\b", re.I)


@dataclass
class StoreContext:
    facts: list[str] = field(default_factory=list)
    cards: list[dict] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    reply_parts: list[str] = field(default_factory=list)

    @property
    def reply(self) -> str | None:
        return " ".join(self.reply_parts) if self.reply_parts else None

    def as_prompt(self) -> str:
        return "\n".join(f"- {f}" for f in self.facts)


_GUEST_NOTE = ("The customer is NOT signed in to the store, so their orders, bag and returns can't be seen. To get help "
               "with a specific order they can sign in (Sign in, top right) and ask again, or use the Track Order page "
               "with their order number and mobile number.")


def _sign_in_reply(what: str) -> str:
    return (f"To {what}, please sign in to your AURA Wear account (Sign in, top right) and ask me again; then I can see "
            "your orders. You can also track any order on the **Track your order** page with your order number and mobile number.")


async def gather(message: str, customer_id: str | None, cart_id: str | None) -> StoreContext | None:
    """Live store context for this message, or None when the message isn't about orders/stock/cart/returns."""
    if not store.available():
        return None
    wants_order = bool(_ORDER.search(message) or _ORDER_NO.search(message))
    wants_return = bool(_RETURN.search(message))
    wants_cart = bool(_CART.search(message))
    wants_product = bool(_GARMENTS.search(message) and (_PRODUCT.search(message) or not (wants_order or wants_return)))
    if not (wants_order or wants_return or wants_cart or wants_product):
        return None

    ctx = StoreContext()
    try:
        who = await store.customer(customer_id) if customer_id else None
        if who:
            ctx.facts.append(f"Customer: {who['name']} (signed in to the store).")

        # ------------------------------------------------ returns (before orders: "return my order")
        if wants_return:
            if not who:
                ctx.facts.append(_GUEST_NOTE)
                ctx.tools.append("guest_prompted")
                if _RETURN_NOW.search(message):
                    ctx.reply_parts.append(_sign_in_reply("start a return"))
            else:
                eligible = await store.returnable_items(who["id"])
                recent = await store.recent_orders(who["id"], limit=5)
                open_returns = [r for o in recent for r in o["returns"]]
                for r in open_returns[:3]:
                    ctx.facts.append(f"Existing return {r['return_number']}: status '{r['status']}'.")
                if _RETURN_NOW.search(message) or not open_returns:
                    ctx.tools.append("return_options")
                    if eligible:
                        ctx.facts.append("Items the customer can return now (delivered in the last 7 days, not final sale): "
                                         + "; ".join(f"{i['product_name']} {i['color']} {i['size']} from {o['order_number']}"
                                                     for o, i in eligible[:5])
                                         + ". A 'Return' button for each is shown under your reply: tell them to tap the "
                                           "item they want to return and choose a reason and pickup or drop-off.")
                        ctx.actions = [{"kind": "return_item", "orderNumber": o["order_number"], "itemId": i["id"],
                                        "label": f"{i['product_name']} ({i['color']}, {i['size']}) · {o['order_number']}"}
                                       for o, i in eligible[:5]]
                        ctx.reply_parts.append("Sure. Tap the item you'd like to return below, then pick a reason and "
                                               "home pickup or drop-off (both free). You'll get a Return ID straight away.")
                    else:
                        ctx.facts.append("No items on this account can be returned right now (returns need delivery in "
                                         "the last 7 days and exclude final-sale items like socks and caps).")
                        ctx.reply_parts.append("I can't see any items on your account that can still be returned: returns "
                                               "are accepted within 7 days of delivery, and final-sale items (socks, caps) "
                                               "aren't returnable.")
                elif open_returns:
                    r = open_returns[0]
                    ctx.tools.append("return_status")
                    ctx.reply_parts.append(f"Your return **{r['return_number']}** is currently **{r['status']}**.")

        # ------------------------------------------------ orders
        if wants_order and not (wants_return and ctx.actions):
            number = _ORDER_NO.search(message)
            if not who:
                if _GUEST_NOTE not in ctx.facts:
                    ctx.facts.append(_GUEST_NOTE)
                ctx.tools.append("guest_prompted")
                if not ctx.reply_parts:
                    ctx.reply_parts.append(_sign_in_reply("check your order"))
            else:
                ctx.tools.append("order_lookup")
                if number:
                    o = await store.order_for_customer(who["id"], number.group(0))
                    orders = [o] if o else []
                    if not o:
                        ctx.facts.append(f"There is no order {number.group(0).upper()} on this customer's account.")
                        ctx.reply_parts.append(f"I can't find {number.group(0).upper()} on your account. Could you check "
                                               "the number? It's on your confirmation page and under My Account.")
                else:
                    orders = await store.recent_orders(who["id"], limit=3)
                    if not orders:
                        ctx.facts.append("This customer has no orders yet.")
                        ctx.reply_parts.append("I don't see any orders on your account yet.")
                for o in orders:
                    ctx.facts.append(store.order_facts(o))
                ctx.cards += [store.order_card(o) for o in orders[:2]]
                if orders and not ctx.reply_parts:
                    o = orders[0]
                    line = f"Your order **{o['order_number']}** is **{o['status']}**"
                    if o.get("tracking_number"):
                        line += f" with {o['courier']} (tracking {o['tracking_number']})"
                    ctx.reply_parts.append(line + ".")

        # ------------------------------------------------ cart
        if wants_cart:
            lines = await store.cart_lines(cart_id) if cart_id else []
            ctx.tools.append("cart_lookup")
            if lines:
                ctx.facts.append("The customer's bag: " + "; ".join(
                    f"{l['name']} {l['color']} {l['size']} x{l['quantity']} ({store.money(l['price'])} each"
                    + (", now sold out" if l["stock"] == 0 else "") + ")" for l in lines) + ".")
                ctx.cards.append(store.cart_card(lines))
                if not ctx.reply_parts:
                    ctx.reply_parts.append(f"Your bag has {len(lines)} item{'s' if len(lines) != 1 else ''}; tap the card below to check out.")
            else:
                ctx.facts.append("The customer's bag is empty.")

        # ------------------------------------------------ products & stock
        if wants_product:
            products, wanted = await store.search_products(message)
            ctx.tools.append("product_search")
            if products:
                ctx.facts += [store.product_facts(p, wanted) for p in products]
                ctx.cards += [store.product_card(p, wanted) for p in products[:2]]
                if not ctx.reply_parts:
                    p = products[0]
                    color_txt = f" in {wanted['color']}" if wanted.get("color") else ""
                    if wanted.get("size"):   # "do you have it in M?" -> answer about M specifically
                        colors = [v["color"] for v in p["variants"] if v["size"] == wanted["size"] and v["stock"] > 0
                                  and (not wanted.get("color") or v["color"] == wanted["color"])]
                        stock = (f"available in size **{wanted['size']}**" + (f" ({', '.join(colors)})" if not wanted.get("color") else "")
                                 if colors else f"sold out in size **{wanted['size']}** right now")
                    else:
                        card = store.product_card(p, wanted)
                        stock = f"in stock in {', '.join(card['sizes'])}" if card["sizes"] else "sold out right now"
                    ctx.reply_parts.append(f"The **{p['name']}**{color_txt} is {stock}, at {store.money(p['price'])}.")
            else:
                ctx.facts.append("No product in the AURA Wear catalogue matches what the customer asked for.")
                if not ctx.reply_parts:
                    ctx.reply_parts.append("I couldn't find that in our catalogue. Try the search box at the top of the page.")
    except Exception as e:   # the store being unreachable must never break the chat
        logger.error(f"store context failed: {e}")
        return None

    ctx.cards = ctx.cards[:3]
    return ctx if (ctx.facts or ctx.actions) else None
