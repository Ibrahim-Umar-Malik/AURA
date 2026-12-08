import "server-only";
import { cookies } from "next/headers";
import { and, asc, desc, eq, gt, ilike, inArray, or, sql, type SQL } from "drizzle-orm";
import {
  cartItems, carts, categories, client, db, events, orderEvents, orderItems, orders, products, returns, variants,
} from "@/db";
import { currentCustomer, visitorId } from "./session";
import { SHIPPING, shippingFee, RETURN_WINDOW_DAYS, CANCEL_WINDOW_HOURS } from "./policy";

export type Product = typeof products.$inferSelect;
export type Variant = typeof variants.$inferSelect;
export type Order = typeof orders.$inferSelect;
export type OrderItem = typeof orderItems.$inferSelect;

export const DEPARTMENTS = [
  { slug: "men", name: "Men" }, { slug: "women", name: "Women" }, { slug: "kids", name: "Kids" },
  { slug: "juniors", name: "Juniors" }, { slug: "accessories", name: "Accessories" },
] as const;

// ---------------------------------------------------------------- analytics events
export async function track(type: string, data: { productId?: number; orderId?: number; data?: object } = {}) {
  try {
    const customer = await currentCustomer();
    await db.insert(events).values({ type, visitorId: await visitorId(), customerId: customer?.id ?? null, ...data });
  } catch (e) {
    console.error("track failed", e);   // analytics must never break shopping
  }
}

// ---------------------------------------------------------------- catalogue
export async function categoriesFor(department: string) {
  return db.select().from(categories).where(eq(categories.department, department)).orderBy(asc(categories.sortOrder));
}

export interface ListFilters {
  department?: string; category?: string; size?: string; color?: string; q?: string;
  sale?: boolean; isNew?: boolean; sort?: string; limit?: number;
}

/** Products with their colours (for swatches) and whether any size is in stock. */
export async function listProducts(f: ListFilters) {
  const where: SQL[] = [eq(products.isActive, true)];
  if (f.department) where.push(eq(products.department, f.department));
  if (f.category) where.push(eq(categories.slug, f.category));
  if (f.sale) where.push(sql`${products.compareAtPrice} is not null`);
  if (f.isNew) where.push(eq(products.isNew, true));
  if (f.q) {
    const term = `%${f.q.trim()}%`;
    where.push(or(ilike(products.name, term), ilike(products.description, term), ilike(categories.name, term),
      ilike(products.department, term))!);
  }
  if (f.size || f.color) {
    const vw: SQL[] = [eq(variants.productId, products.id), gt(variants.stock, 0)];
    if (f.size) vw.push(eq(variants.size, f.size));
    if (f.color) vw.push(eq(variants.color, f.color));
    where.push(sql`exists (select 1 from ${variants} where ${and(...vw)})`);
  }
  const order = f.sort === "price-asc" ? asc(products.price) : f.sort === "price-desc" ? desc(products.price)
    : f.sort === "popular" ? desc(sql`(select count(*) from ${orderItems} where ${orderItems.productId} = ${products.id})`)
    : desc(products.isNew);
  const rows = await db.select({ p: products, categoryName: categories.name }).from(products)
    .innerJoin(categories, eq(categories.id, products.categoryId))
    .where(and(...where)).orderBy(order, asc(products.id)).limit(f.limit ?? 200);
  const ids = rows.map((r) => r.p.id);
  const vs = ids.length ? await db.select().from(variants).where(inArray(variants.productId, ids)) : [];
  return rows.map(({ p, categoryName }) => {
    const own = vs.filter((v) => v.productId === p.id);
    const colors = [...new Map(own.map((v) => [v.color, v.colorHex])).entries()].map(([name, hex]) => ({ name, hex }));
    return { ...p, categoryName, colors, inStock: own.some((v) => v.stock > 0) };
  });
}

export type ProductCardData = Awaited<ReturnType<typeof listProducts>>[number];

export async function getProduct(slug: string) {
  const [row] = await db.select({ p: products, category: categories }).from(products)
    .innerJoin(categories, eq(categories.id, products.categoryId)).where(eq(products.slug, slug));
  if (!row) return null;
  const vs = await db.select().from(variants).where(eq(variants.productId, row.p.id)).orderBy(asc(variants.id));
  return { ...row.p, category: row.category, variants: vs };
}

export async function filterOptions(department?: string) {
  const rows = await db.selectDistinct({ size: variants.size, color: variants.color, hex: variants.colorHex })
    .from(variants).innerJoin(products, eq(products.id, variants.productId))
    .where(department ? eq(products.department, department) : undefined);
  const sizeOrder = ["XS", "S", "M", "L", "XL", "XXL"];
  const sizes = [...new Set(rows.map((r) => r.size))].sort((a, b) => {
    const ia = sizeOrder.indexOf(a), ib = sizeOrder.indexOf(b);
    if (ia >= 0 && ib >= 0) return ia - ib;
    return a.localeCompare(b, undefined, { numeric: true });
  });
  const colors = [...new Map(rows.map((r) => [r.color, r.hex])).entries()].map(([name, hex]) => ({ name, hex }))
    .sort((a, b) => a.name.localeCompare(b.name));
  return { sizes, colors };
}

// ---------------------------------------------------------------- cart
const CART_COOKIE = "aw_cart";

async function cartIdFromCookie() {
  return (await cookies()).get(CART_COOKIE)?.value ?? null;
}

/** The visitor's active cart (signed-in customers keep one cart across devices). */
export async function findCart() {
  const customer = await currentCustomer();
  if (customer) {
    const [c] = await db.select().from(carts)
      .where(and(eq(carts.customerId, customer.id), eq(carts.status, "active"))).orderBy(desc(carts.updatedAt)).limit(1);
    if (c) return c;
  }
  const id = await cartIdFromCookie();
  if (!id || !/^[0-9a-f-]{36}$/.test(id)) return null;
  const [c] = await db.select().from(carts).where(and(eq(carts.id, id), eq(carts.status, "active")));
  return c ?? null;
}

export async function getOrCreateCart() {
  const existing = await findCart();
  if (existing) return existing;
  const customer = await currentCustomer();
  const [c] = await db.insert(carts).values({ customerId: customer?.id ?? null }).returning();
  (await cookies()).set(CART_COOKIE, c.id, { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 60 });
  return c;
}

export async function cartLines(cartId: string) {
  return db.select({ item: cartItems, v: variants, p: products }).from(cartItems)
    .innerJoin(variants, eq(variants.id, cartItems.variantId))
    .innerJoin(products, eq(products.id, variants.productId))
    .where(eq(cartItems.cartId, cartId)).orderBy(asc(cartItems.id));
}

export type CartLine = Awaited<ReturnType<typeof cartLines>>[number];

export async function getCart() {
  const cart = await findCart();
  const lines = cart ? await cartLines(cart.id) : [];
  const subtotal = lines.reduce((s, l) => s + l.p.price * l.item.quantity, 0);
  const count = lines.reduce((s, l) => s + l.item.quantity, 0);
  return { cart, lines, subtotal, count };
}

/** After login: move the guest cart's items into the customer's cart. */
export async function attachCartToCustomer(customerId: string) {
  const guestId = await cartIdFromCookie();
  const [own] = await db.select().from(carts)
    .where(and(eq(carts.customerId, customerId), eq(carts.status, "active"))).orderBy(desc(carts.updatedAt)).limit(1);
  if (!guestId || guestId === own?.id) return;
  const [guest] = await db.select().from(carts).where(and(eq(carts.id, guestId), eq(carts.status, "active")));
  if (!guest) return;
  if (!own) {
    await db.update(carts).set({ customerId }).where(eq(carts.id, guest.id));
    return;
  }
  for (const line of await db.select().from(cartItems).where(eq(cartItems.cartId, guest.id))) {
    await db.insert(cartItems).values({ cartId: own.id, variantId: line.variantId, quantity: line.quantity })
      .onConflictDoUpdate({ target: [cartItems.cartId, cartItems.variantId], set: { quantity: sql`${cartItems.quantity} + ${line.quantity}` } });
  }
  await db.delete(carts).where(eq(carts.id, guest.id));
  await db.update(carts).set({ updatedAt: new Date() }).where(eq(carts.id, own.id));
}

export async function touchCart(cartId: string) {
  await db.update(carts).set({ updatedAt: new Date() }).where(eq(carts.id, cartId));
}

// ---------------------------------------------------------------- orders
async function nextNumber(prefix: "ORD" | "RET") {
  const year = new Date().getFullYear();
  const [r] = await client`insert into store.sequences (name, value) values (${`${prefix === "ORD" ? "order" : "return"}-${year}`}, 1)
    on conflict (name) do update set value = store.sequences.value + 1 returning value`;
  return `${prefix}-${year}-${String(r.value).padStart(6, "0")}`;
}

export interface CheckoutInput {
  name: string; email: string; phone: string; city: string; address: string; shippingMethod: keyof typeof SHIPPING;
}

/** Place a cash-on-delivery order from the active cart. Checks stock and reserves it atomically. */
export async function placeOrder(input: CheckoutInput) {
  const cart = await findCart();
  if (!cart) throw new Error("Your cart is empty.");
  const lines = await cartLines(cart.id);
  if (!lines.length) throw new Error("Your cart is empty.");
  const method = SHIPPING[input.shippingMethod];
  if (!method) throw new Error("Choose a delivery option.");
  const cities: readonly string[] | null = method.cities;
  if (cities && !cities.includes(input.city)) {
    throw new Error(`${method.label} is only available in ${cities.join(", ")}.`);
  }
  const subtotal = lines.reduce((s, l) => s + l.p.price * l.item.quantity, 0);
  const fee = shippingFee(input.shippingMethod, subtotal);
  const total = subtotal + fee;
  if (total > 50000) throw new Error("Cash on delivery is available on orders up to Rs. 50,000.");
  const customer = await currentCustomer();
  const orderNumber = await nextNumber("ORD");

  const order = await db.transaction(async (tx) => {
    for (const l of lines) {
      const updated = await tx.update(variants).set({ stock: sql`${variants.stock} - ${l.item.quantity}` })
        .where(and(eq(variants.id, l.v.id), sql`${variants.stock} >= ${l.item.quantity}`)).returning({ id: variants.id });
      if (!updated.length) throw new Error(`Sorry, ${l.p.name} (${l.v.color}, ${l.v.size}) just went out of stock.`);
    }
    const [o] = await tx.insert(orders).values({
      orderNumber, customerId: customer?.id ?? null, cartId: cart.id, name: input.name, email: input.email,
      phone: input.phone, city: input.city, address: input.address, shippingMethod: input.shippingMethod,
      subtotal, shippingFee: fee, total, status: "Pending",
    }).returning();
    await tx.insert(orderItems).values(lines.map((l) => ({
      orderId: o.id, variantId: l.v.id, productId: l.p.id, productName: l.p.name, color: l.v.color, size: l.v.size,
      unitPrice: l.p.price, quantity: l.item.quantity, finalSale: l.p.finalSale,
    })));
    await tx.insert(orderEvents).values({ orderId: o.id, status: "Pending", note: "Order placed (cash on delivery)", actor: "customer" });
    await tx.update(carts).set({ status: "converted", convertedAt: new Date(), updatedAt: new Date() }).where(eq(carts.id, cart.id));
    return o;
  });
  const jar = await cookies();
  jar.delete(CART_COOKIE);
  await rememberGuestOrder(order.orderNumber);
  await track("purchase", { orderId: order.id, data: { total } });
  return order;
}

// Orders this browser may view without signing in (placed here, or looked up with order number + phone).
const GUEST_ORDERS = "aw_orders";

export async function rememberGuestOrder(orderNumber: string) {
  const jar = await cookies();
  const list = (jar.get(GUEST_ORDERS)?.value ?? "").split(",").filter(Boolean);
  const next = [orderNumber, ...list.filter((n) => n !== orderNumber)].slice(0, 20);
  jar.set(GUEST_ORDERS, next.join(","), { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 90 });
}

/** Can the current visitor see this order? Owners always; guests only for orders remembered in this browser. */
export async function canView(o: Order) {
  const customer = await currentCustomer();
  if (customer && o.customerId === customer.id) return true;
  const list = ((await cookies()).get(GUEST_ORDERS)?.value ?? "").split(",");
  return list.includes(o.orderNumber);
}

export async function ordersForCustomer(customerId: string) {
  return db.select().from(orders).where(eq(orders.customerId, customerId)).orderBy(desc(orders.placedAt));
}

export async function orderDetail(orderNumber: string) {
  const [o] = await db.select().from(orders).where(eq(orders.orderNumber, orderNumber));
  if (!o) return null;
  const items = await db.select().from(orderItems).where(eq(orderItems.orderId, o.id)).orderBy(asc(orderItems.id));
  const timeline = await db.select().from(orderEvents).where(eq(orderEvents.orderId, o.id)).orderBy(asc(orderEvents.createdAt));
  const rets = await db.select().from(returns).where(eq(returns.orderId, o.id)).orderBy(asc(returns.createdAt));
  return { order: o, items, timeline, returns: rets };
}

export function canCancel(o: Order) {
  return ["Pending", "Confirmed"].includes(o.status)
    && Date.now() - o.placedAt.getTime() < CANCEL_WINDOW_HOURS * 3600_000;
}

export function returnDeadline(o: Order) {
  return o.deliveredAt ? new Date(o.deliveredAt.getTime() + RETURN_WINDOW_DAYS * 86400_000) : null;
}

export function canReturn(o: Order, item: OrderItem, existing: { orderItemId: number }[]) {
  const deadline = returnDeadline(o);
  return ["Delivered", "Return Requested"].includes(o.status) && !!deadline && deadline.getTime() > Date.now()
    && !item.finalSale && !existing.some((r) => r.orderItemId === item.id);
}

export async function cancelOrder(o: Order, actor: string) {
  if (!canCancel(o)) throw new Error("This order can no longer be cancelled.");
  await db.transaction(async (tx) => {
    await tx.update(orders).set({ status: "Cancelled", cancelledAt: new Date(), updatedAt: new Date() }).where(eq(orders.id, o.id));
    await tx.insert(orderEvents).values({ orderId: o.id, status: "Cancelled", note: "Cancelled by customer", actor });
    for (const it of await tx.select().from(orderItems).where(eq(orderItems.orderId, o.id))) {
      if (it.variantId) await tx.update(variants).set({ stock: sql`${variants.stock} + ${it.quantity}` }).where(eq(variants.id, it.variantId));
    }
  });
}

export async function requestReturn(o: Order, item: OrderItem, reason: string, method: "pickup" | "dropoff",
                                    details: string | null, source: "store" | "aura_chat") {
  const existing = await db.select().from(returns).where(eq(returns.orderId, o.id));
  if (!canReturn(o, item, existing)) throw new Error("This item can't be returned.");
  const returnNumber = await nextNumber("RET");
  const [r] = await db.insert(returns).values({
    returnNumber, orderId: o.id, orderItemId: item.id, customerId: o.customerId, quantity: item.quantity,
    reason, details, method, source,
  }).returning();
  await db.update(orders).set({ status: "Return Requested", updatedAt: new Date() }).where(eq(orders.id, o.id));
  await db.insert(orderEvents).values({ orderId: o.id, status: "Return Requested", note: `${returnNumber}: ${item.productName} (${reason})`, actor: "customer" });
  return r;
}
