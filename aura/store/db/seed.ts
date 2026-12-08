/**
 * Seed the store.
 *
 *   npm run db:seed              catalogue only (categories, products, variants with stock)
 *   npm run db:seed -- --demo    + demo history: customers, orders, carts, returns, funnel events
 *   npm run db:seed -- --reset-demo   delete every demo row (is_demo = true), keep real data
 *
 * Demo rows are flagged is_demo = true and are hidden by the dashboard's "Real users only" filter,
 * so analytics shown as real never include generated data.
 */
import "dotenv/config";
import bcrypt from "bcryptjs";
import { eq } from "drizzle-orm";
import { CARE, CATEGORIES, COLORS, PRODUCTS } from "./catalogue";
import {
  cartItems, carts, categories, client, customers, db, events, orderEvents, orderItems, orders,
  products, returns, variants,
} from "./index";

// Deterministic randomness so every seed produces the same store.
let state = 20261208;
const rand = () => ((state = (state * 1664525 + 1013904223) % 4294967296) / 4294967296);
const pick = <T,>(a: readonly T[]) => a[Math.floor(rand() * a.length)];
const between = (lo: number, hi: number) => lo + Math.floor(rand() * (hi - lo + 1));
const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

async function seedCatalogue() {
  for (const [i, c] of CATEGORIES.entries()) {
    await db.insert(categories).values({ ...c, sortOrder: i })
      .onConflictDoUpdate({ target: categories.slug, set: { name: c.name, department: c.department, sortOrder: i } });
  }
  const cats = Object.fromEntries((await db.select().from(categories)).map((c) => [c.slug, c]));

  let variantCount = 0;
  for (const p of PRODUCTS) {
    const cat = cats[p.category];
    const slug = slugify(p.name);
    const values = {
      slug, name: p.name, description: p.description, categoryId: cat.id, department: cat.department,
      garment: p.garment, price: p.sale ?? p.price, compareAtPrice: p.sale ? p.price : null,
      material: p.material, fit: p.fit ?? null, care: CARE, finalSale: p.finalSale ?? false, isNew: p.isNew ?? false,
    };
    const [row] = await db.insert(products).values(values)
      .onConflictDoUpdate({ target: products.slug, set: values }).returning();
    for (const color of p.colors) {
      for (const size of p.sizes) {
        const sku = `AW-${row.id.toString().padStart(3, "0")}-${slugify(color).toUpperCase()}-${size.replace(/[^A-Za-z0-9]/g, "")}`;
        // Mostly in stock, some low, a few sold out, so stock questions have real answers.
        const r = rand();
        const stock = r < 0.08 ? 0 : r < 0.25 ? between(1, 4) : between(8, 60);
        await db.insert(variants).values({ productId: row.id, sku, color, colorHex: COLORS[color], size, stock })
          .onConflictDoNothing({ target: variants.sku });
        variantCount++;
      }
    }
  }
  console.log(`catalogue: ${CATEGORIES.length} categories, ${PRODUCTS.length} products, ${variantCount} variants`);
}

// ---------------------------------------------------------------- demo history
const FIRST = ["Ali", "Ayesha", "Hamza", "Fatima", "Usman", "Zainab", "Bilal", "Hira", "Ahmed", "Mahnoor", "Hassan",
  "Sana", "Saad", "Iqra", "Omar", "Maryam", "Danish", "Amna", "Faizan", "Noor", "Taha", "Rabia", "Shahzaib", "Areeba"];
const LAST = ["Khan", "Ahmed", "Malik", "Hussain", "Qureshi", "Butt", "Shah", "Raza", "Siddiqui", "Chaudhry", "Iqbal", "Sheikh"];
const CITIES = ["Karachi", "Lahore", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Hyderabad", "Sialkot", "Quetta"];
const AREAS = ["DHA Phase 5", "Gulberg III", "F-8/3", "Bahria Town", "Model Town", "Gulshan-e-Iqbal", "Johar Town", "Cantt", "Satellite Town"];
const COURIERS = ["TCS", "Leopards", "M&P", "PostEx"];

function feeFor(method: string, subtotal: number) {
  if (method === "same_day") return 800;
  if (method === "express") return 500;
  return subtotal >= 2000 ? 0 : 200;
}

async function seq(name: string) {
  const [r] = await client`insert into store.sequences (name, value) values (${name}, 1)
    on conflict (name) do update set value = store.sequences.value + 1 returning value`;
  return r.value as number;
}

async function seedDemo() {
  const allVariants = await db.select({ v: variants, p: products }).from(variants)
    .innerJoin(products, eq(products.id, variants.productId));
  const passwordHash = await bcrypt.hash("demo-account-no-login", 10);
  const DAY = 86400_000;
  const now = Date.now();

  // customers
  const custRows = [];
  for (let i = 0; i < 60; i++) {
    const first = pick(FIRST), last = pick(LAST), city = pick(CITIES);
    custRows.push({
      email: `demo.${first.toLowerCase()}.${last.toLowerCase()}${i}@example.com`,
      passwordHash, name: `${first} ${last}`, phone: `03${between(0, 4)}${between(10000000, 99999999)}`,
      city, address: `House ${between(1, 300)}, ${pick(AREAS)}, ${city}`, isDemo: true,
      createdAt: new Date(now - between(20, 120) * DAY),
    });
  }
  const custs = await db.insert(customers).values(custRows).onConflictDoNothing().returning();

  // orders (with their converted carts and funnel events)
  let orderCount = 0;
  const delivered: { orderId: number; items: { id: number; quantity: number }[]; customerId: string | null; at: Date }[] = [];
  for (let i = 0; i < 260; i++) {
    const c = pick(custs);
    const ageDays = Math.pow(rand(), 1.4) * 90;              // more recent orders than old ones
    const placed = new Date(now - ageDays * DAY - between(0, 86400) * 1000);
    const lines = Array.from({ length: between(1, 3) }, () => pick(allVariants));
    const subtotal = lines.reduce((s, l) => s + l.p.price, 0);
    const method = rand() < 0.75 ? "standard" : rand() < 0.7 ? "express" : "same_day";
    const fee = feeFor(method, subtotal);

    // status from age: old orders delivered (some cancelled), recent ones still moving
    let status: string;
    if (rand() < 0.06) status = "Cancelled";
    else if (ageDays > 9) status = "Delivered";
    else if (ageDays > 5) status = pick(["Delivered", "Delivered", "Out for Delivery", "Dispatched"]);
    else if (ageDays > 2) status = pick(["Dispatched", "Processing", "Out for Delivery"]);
    else status = pick(["Pending", "Confirmed", "Processing"]);

    const visitor = `demo-v-${c.id.slice(0, 8)}`;
    const [cart] = await db.insert(carts).values({
      customerId: c.id, status: "converted", isDemo: true, createdAt: new Date(placed.getTime() - 20 * 60_000),
      updatedAt: placed, convertedAt: placed,
    }).returning();
    const n = await seq(`order-${placed.getFullYear()}`);
    const flow = ["Pending", "Confirmed", "Processing", "Dispatched", "Out for Delivery", "Delivered"];
    const reached = status === "Cancelled" ? ["Pending", "Cancelled"] : flow.slice(0, flow.indexOf(status) + 1);
    const dispatched = reached.includes("Dispatched");
    const [o] = await db.insert(orders).values({
      orderNumber: `ORD-${placed.getFullYear()}-${String(n).padStart(6, "0")}`, customerId: c.id, cartId: cart.id,
      name: c.name, email: c.email, phone: c.phone ?? "", city: c.city ?? "Lahore", address: c.address ?? "",
      shippingMethod: method, subtotal, shippingFee: fee, total: subtotal + fee, status,
      courier: dispatched ? pick(COURIERS) : null,
      trackingNumber: dispatched ? `${between(100000000, 999999999)}` : null,
      isDemo: true, placedAt: placed, updatedAt: placed,
      deliveredAt: status === "Delivered" ? new Date(placed.getTime() + between(2, 6) * DAY) : null,
      cancelledAt: status === "Cancelled" ? new Date(placed.getTime() + 40 * 60_000) : null,
    }).returning();
    const items = await db.insert(orderItems).values(lines.map((l) => ({
      orderId: o.id, variantId: l.v.id, productId: l.p.id, productName: l.p.name, color: l.v.color, size: l.v.size,
      unitPrice: l.p.price, quantity: 1, finalSale: l.p.finalSale,
    }))).returning();
    await db.insert(orderEvents).values(reached.map((s, k) => ({
      orderId: o.id, status: s, actor: s === "Cancelled" ? "customer" : "system",
      createdAt: new Date(placed.getTime() + k * between(4, 30) * 3600_000 * (s === "Cancelled" ? 0.02 : 1)),
    })));
    await db.insert(events).values([
      ...lines.map((l) => ({ type: "product_view", visitorId: visitor, customerId: c.id, productId: l.p.id, isDemo: true, createdAt: new Date(placed.getTime() - 25 * 60_000) })),
      ...lines.map((l) => ({ type: "add_to_cart", visitorId: visitor, customerId: c.id, productId: l.p.id, isDemo: true, createdAt: new Date(placed.getTime() - 18 * 60_000) })),
      { type: "checkout_start", visitorId: visitor, customerId: c.id, isDemo: true, createdAt: new Date(placed.getTime() - 5 * 60_000) },
      { type: "purchase", visitorId: visitor, customerId: c.id, orderId: o.id, isDemo: true, createdAt: placed },
    ]);
    if (status === "Delivered") delivered.push({ orderId: o.id, items: items.map((x) => ({ id: x.id, quantity: x.quantity })), customerId: c.id, at: o.deliveredAt! });
    orderCount++;
  }

  // abandoned carts + browsing that never reached checkout
  let abandoned = 0;
  for (let i = 0; i < 140; i++) {
    const guest = rand() < 0.4;
    const c = guest ? null : pick(custs);
    const at = new Date(now - (Math.pow(rand(), 1.3) * 60 + 0.1) * DAY);
    const visitor = `demo-v-${c ? c.id.slice(0, 8) : "g" + i}`;
    const lines = Array.from({ length: between(1, 3) }, () => pick(allVariants));
    const [cart] = await db.insert(carts).values({ customerId: c?.id ?? null, status: "active", isDemo: true, createdAt: at, updatedAt: at }).returning();
    await db.insert(cartItems).values(lines.map((l) => ({ cartId: cart.id, variantId: l.v.id, quantity: 1, addedAt: at })))
      .onConflictDoNothing();
    await db.insert(events).values([
      ...lines.map((l) => ({ type: "product_view", visitorId: visitor, customerId: c?.id ?? null, productId: l.p.id, isDemo: true, createdAt: at })),
      ...lines.map((l) => ({ type: "add_to_cart", visitorId: visitor, customerId: c?.id ?? null, productId: l.p.id, isDemo: true, createdAt: at })),
      ...(rand() < 0.35 ? [{ type: "checkout_start", visitorId: visitor, customerId: c?.id ?? null, isDemo: true, createdAt: at }] : []),
    ]);
    abandoned++;
  }
  for (let i = 0; i < 900; i++) {   // window shoppers
    const at = new Date(now - Math.pow(rand(), 1.3) * 60 * DAY);
    await db.insert(events).values({ type: "product_view", visitorId: `demo-v-b${i % 400}`, productId: pick(allVariants).p.id, isDemo: true, createdAt: at });
  }

  // returns on some delivered orders
  let returnCount = 0;
  const RET = ["Return Requested", "Pickup Scheduled", "In Transit", "Received at Warehouse", "Inspection Complete", "Refund Initiated", "Refund Completed"];
  for (const d of delivered.filter(() => rand() < 0.09)) {
    const n = await seq(`return-${d.at.getFullYear()}`);
    const item = pick(d.items);
    await db.insert(returns).values({
      returnNumber: `RET-${d.at.getFullYear()}-${String(n).padStart(6, "0")}`, orderId: d.orderId, orderItemId: item.id,
      customerId: d.customerId, quantity: 1, reason: pick(["Wrong size", "Damaged or defective", "Not as described", "Wrong item received"]),
      method: rand() < 0.7 ? "pickup" : "dropoff", status: pick(RET), source: "store", isDemo: true,
      createdAt: new Date(d.at.getTime() + between(1, 5) * DAY),
    });
    await db.update(orders).set({ status: "Return Requested" }).where(eq(orders.id, d.orderId));
    returnCount++;
  }
  console.log(`demo history: ${custs.length} customers, ${orderCount} orders, ${abandoned} abandoned carts, ${returnCount} returns`);
}

async function resetDemo() {
  await client`delete from store.events where is_demo`;
  await client`delete from store.returns where is_demo`;
  await client`delete from store.orders where is_demo`;
  await client`delete from store.carts where is_demo`;
  await client`delete from store.customers where is_demo`;
  console.log("demo rows removed (real data kept)");
}

async function main() {
  const args = process.argv.slice(2);
  if (args.includes("--reset-demo")) await resetDemo();
  else {
    await seedCatalogue();
    if (args.includes("--demo")) {
      const [{ count }] = await client`select count(*)::int as count from store.orders where is_demo`;
      if (count > 0) console.log(`demo history already present (${count} orders); run --reset-demo first to regenerate`);
      else await seedDemo();
    }
  }
  await client.end();
}

main().catch(async (e) => {
  console.error(e);
  await client.end();
  process.exit(1);
});
