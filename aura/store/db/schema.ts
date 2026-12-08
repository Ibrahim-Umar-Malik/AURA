/**
 * AURA Wear store database (Postgres schema "store").
 *
 * The AURA backend reads these tables (orders, products, carts) to answer customers and writes
 * return requests started from the chat. AURA's own tables (conversations, messages...) live in
 * the "public" schema of the same database.
 *
 * Rows created by the seed script have is_demo = true so analytics can show real activity only.
 */
import { sql } from "drizzle-orm";
import {
  boolean, index, integer, jsonb, pgSchema, serial, text, timestamp, uniqueIndex, uuid, varchar,
} from "drizzle-orm/pg-core";

export const store = pgSchema("store");

const now = () => timestamp({ withTimezone: true }).notNull().defaultNow();

// ---------------------------------------------------------------- catalogue
export const categories = store.table("categories", {
  id: serial().primaryKey(),
  slug: varchar({ length: 80 }).notNull().unique(),
  name: varchar({ length: 120 }).notNull(),
  department: varchar({ length: 30 }).notNull(), // men | women | kids | juniors | accessories
  sortOrder: integer().notNull().default(0),
});

export const products = store.table("products", {
  id: serial().primaryKey(),
  slug: varchar({ length: 160 }).notNull().unique(),
  name: varchar({ length: 200 }).notNull(),
  description: text().notNull(),
  categoryId: integer().notNull().references(() => categories.id),
  department: varchar({ length: 30 }).notNull(),
  garment: varchar({ length: 40 }).notNull(),     // drives the product illustration
  price: integer().notNull(),                      // PKR, whole rupees
  compareAtPrice: integer(),                       // original price when on sale
  material: varchar({ length: 200 }),
  fit: varchar({ length: 80 }),
  care: varchar({ length: 300 }),
  finalSale: boolean().notNull().default(false),   // not returnable (KB: "Final Sale")
  isNew: boolean().notNull().default(false),
  isActive: boolean().notNull().default(true),
  createdAt: now(),
}, (t) => [index("products_category_idx").on(t.categoryId), index("products_department_idx").on(t.department)]);

export const variants = store.table("variants", {
  id: serial().primaryKey(),
  productId: integer().notNull().references(() => products.id, { onDelete: "cascade" }),
  sku: varchar({ length: 60 }).notNull().unique(),
  color: varchar({ length: 40 }).notNull(),
  colorHex: varchar({ length: 9 }).notNull(),
  size: varchar({ length: 12 }).notNull(),
  stock: integer().notNull().default(0),
}, (t) => [index("variants_product_idx").on(t.productId)]);

// ---------------------------------------------------------------- customers
export const customers = store.table("customers", {
  id: uuid().primaryKey().defaultRandom(),
  email: varchar({ length: 200 }).notNull().unique(),
  passwordHash: varchar({ length: 200 }).notNull(),
  name: varchar({ length: 120 }).notNull(),
  phone: varchar({ length: 30 }),
  city: varchar({ length: 80 }),
  address: text(),
  isDemo: boolean().notNull().default(false),
  createdAt: now(),
  lastLoginAt: timestamp({ withTimezone: true }),
});

// ---------------------------------------------------------------- carts
export const carts = store.table("carts", {
  id: uuid().primaryKey().defaultRandom(),
  customerId: uuid().references(() => customers.id),
  status: varchar({ length: 20 }).notNull().default("active"), // active | converted
  isDemo: boolean().notNull().default(false),
  createdAt: now(),
  updatedAt: now(),
  convertedAt: timestamp({ withTimezone: true }),
  remindedAt: timestamp({ withTimezone: true }),   // AURA nudged the customer about this cart
}, (t) => [index("carts_customer_idx").on(t.customerId), index("carts_status_idx").on(t.status, t.updatedAt)]);

export const cartItems = store.table("cart_items", {
  id: serial().primaryKey(),
  cartId: uuid().notNull().references(() => carts.id, { onDelete: "cascade" }),
  variantId: integer().notNull().references(() => variants.id),
  quantity: integer().notNull(),
  addedAt: now(),
}, (t) => [uniqueIndex("cart_items_unique").on(t.cartId, t.variantId)]);

// ---------------------------------------------------------------- orders
export const ORDER_STATUSES = [
  "Pending", "Confirmed", "Processing", "Dispatched", "Out for Delivery", "Delivered", "Cancelled",
  "Return Requested",
] as const;

export const orders = store.table("orders", {
  id: serial().primaryKey(),
  orderNumber: varchar({ length: 30 }).notNull().unique(),   // ORD-2026-000123
  customerId: uuid().references(() => customers.id),
  cartId: uuid(),
  name: varchar({ length: 120 }).notNull(),
  email: varchar({ length: 200 }).notNull(),
  phone: varchar({ length: 30 }).notNull(),
  city: varchar({ length: 80 }).notNull(),
  address: text().notNull(),
  shippingMethod: varchar({ length: 20 }).notNull(),           // standard | express | same_day
  paymentMethod: varchar({ length: 20 }).notNull().default("cod"),
  subtotal: integer().notNull(),
  shippingFee: integer().notNull(),
  total: integer().notNull(),
  status: varchar({ length: 30 }).notNull().default("Pending"),
  courier: varchar({ length: 60 }),
  trackingNumber: varchar({ length: 60 }),
  isDemo: boolean().notNull().default(false),
  placedAt: now(),
  updatedAt: now(),
  deliveredAt: timestamp({ withTimezone: true }),
  cancelledAt: timestamp({ withTimezone: true }),
}, (t) => [index("orders_customer_idx").on(t.customerId), index("orders_placed_idx").on(t.placedAt)]);

export const orderItems = store.table("order_items", {
  id: serial().primaryKey(),
  orderId: integer().notNull().references(() => orders.id, { onDelete: "cascade" }),
  variantId: integer().references(() => variants.id),
  productId: integer().references(() => products.id),
  productName: varchar({ length: 200 }).notNull(),
  color: varchar({ length: 40 }).notNull(),
  size: varchar({ length: 12 }).notNull(),
  unitPrice: integer().notNull(),
  quantity: integer().notNull(),
  finalSale: boolean().notNull().default(false),
});

/** Status timeline shown on the order tracking page. */
export const orderEvents = store.table("order_events", {
  id: serial().primaryKey(),
  orderId: integer().notNull().references(() => orders.id, { onDelete: "cascade" }),
  status: varchar({ length: 30 }).notNull(),
  note: text(),
  actor: varchar({ length: 40 }).notNull().default("system"),   // system | customer | admin:<name>
  createdAt: now(),
});

// ---------------------------------------------------------------- returns
export const RETURN_STATUSES = [
  "Return Requested", "Pickup Scheduled", "In Transit", "Received at Warehouse",
  "Inspection Complete", "Refund Initiated", "Refund Completed", "Rejected",
] as const;

export const returns = store.table("returns", {
  id: serial().primaryKey(),
  returnNumber: varchar({ length: 30 }).notNull().unique(),     // RET-2026-000045
  orderId: integer().notNull().references(() => orders.id),
  orderItemId: integer().notNull().references(() => orderItems.id),
  customerId: uuid().references(() => customers.id),
  quantity: integer().notNull(),
  reason: varchar({ length: 60 }).notNull(),
  details: text(),
  method: varchar({ length: 20 }).notNull(),                     // pickup | dropoff
  status: varchar({ length: 30 }).notNull().default("Return Requested"),
  source: varchar({ length: 20 }).notNull().default("store"),    // store | aura_chat
  isDemo: boolean().notNull().default(false),
  createdAt: now(),
  updatedAt: now(),
});

// ---------------------------------------------------------------- behaviour analytics
/** Funnel events: product_view, add_to_cart, checkout_start, purchase, search. */
export const events = store.table("events", {
  id: serial().primaryKey(),
  type: varchar({ length: 30 }).notNull(),
  visitorId: varchar({ length: 64 }).notNull(),   // anonymous cookie id
  customerId: uuid(),
  productId: integer(),
  orderId: integer(),
  data: jsonb(),
  isDemo: boolean().notNull().default(false),
  createdAt: now(),
}, (t) => [index("events_type_time_idx").on(t.type, t.createdAt)]);

export const sequences = store.table("sequences", {
  name: varchar({ length: 30 }).primaryKey(),
  value: integer().notNull().default(0),
});

export const nextSequence = (name: string) =>
  sql<number>`(insert into store.sequences (name, value) values (${name}, 1)
               on conflict (name) do update set value = store.sequences.value + 1
               returning value)`;
