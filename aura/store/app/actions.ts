"use server";

import bcrypt from "bcryptjs";
import { and, eq } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { cartItems, customers, db, orderItems, variants } from "@/db";
import { CITIES, RETURN_REASONS, SHIPPING } from "@/lib/policy";
import { currentCustomer, endSession, startSession } from "@/lib/session";
import {
  attachCartToCustomer, cancelOrder, findCart, getOrCreateCart, orderDetail, placeOrder, requestReturn, touchCart, track,
} from "@/lib/store";

export type FormState = { error?: string; ok?: string } | undefined;

// ---------------------------------------------------------------- cart
export async function addToCart(variantId: number, quantity = 1): Promise<FormState> {
  const [v] = await db.select().from(variants).where(eq(variants.id, variantId));
  if (!v) return { error: "That item isn't available." };
  const cart = await getOrCreateCart();
  const [line] = await db.select().from(cartItems).where(and(eq(cartItems.cartId, cart.id), eq(cartItems.variantId, variantId)));
  const wanted = (line?.quantity ?? 0) + quantity;
  if (wanted > v.stock) return { error: v.stock === 0 ? "Sorry, that size is sold out." : `Only ${v.stock} left in stock.` };
  await db.insert(cartItems).values({ cartId: cart.id, variantId, quantity })
    .onConflictDoUpdate({ target: [cartItems.cartId, cartItems.variantId], set: { quantity: wanted } });
  await touchCart(cart.id);
  await track("add_to_cart", { productId: v.productId, data: { variantId, quantity } });
  revalidatePath("/", "layout");
  return { ok: "Added to bag" };
}

export async function updateCartLine(variantId: number, quantity: number) {
  const cart = await findCart();
  if (!cart) return;
  if (quantity <= 0) {
    await db.delete(cartItems).where(and(eq(cartItems.cartId, cart.id), eq(cartItems.variantId, variantId)));
  } else {
    const [v] = await db.select().from(variants).where(eq(variants.id, variantId));
    await db.update(cartItems).set({ quantity: Math.min(quantity, v?.stock ?? quantity) })
      .where(and(eq(cartItems.cartId, cart.id), eq(cartItems.variantId, variantId)));
  }
  await touchCart(cart.id);
  revalidatePath("/", "layout");
}

// ---------------------------------------------------------------- checkout
const checkoutSchema = z.object({
  name: z.string().trim().min(2, "Enter your full name").max(120),
  email: z.string().trim().email("Enter a valid email"),
  phone: z.string().trim().regex(/^(\+92|0)3\d{2}[- ]?\d{7}$/, "Enter a Pakistani mobile number, e.g. 0300 1234567"),
  city: z.enum(CITIES as [string, ...string[]], { message: "Choose your city" }),
  address: z.string().trim().min(8, "Enter your full address").max(400),
  shippingMethod: z.enum(Object.keys(SHIPPING) as [keyof typeof SHIPPING, ...(keyof typeof SHIPPING)[]]),
});

export async function checkout(_: FormState, form: FormData): Promise<FormState> {
  const parsed = checkoutSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { error: parsed.error.issues[0].message };
  let orderNumber: string;
  try {
    const order = await placeOrder(parsed.data);
    orderNumber = order.orderNumber;
    const customer = await currentCustomer();
    if (customer && (!customer.phone || !customer.address)) {
      await db.update(customers).set({ phone: parsed.data.phone, city: parsed.data.city, address: parsed.data.address })
        .where(eq(customers.id, customer.id));
    }
  } catch (e) {
    return { error: e instanceof Error ? e.message : "Something went wrong placing your order." };
  }
  revalidatePath("/", "layout");
  redirect(`/order/${orderNumber}?placed=1`);
}

export async function startCheckout() {
  await track("checkout_start");
  redirect("/checkout");
}

// ---------------------------------------------------------------- account
const registerSchema = z.object({
  name: z.string().trim().min(2, "Enter your name").max(120),
  email: z.string().trim().toLowerCase().email("Enter a valid email"),
  password: z.string().min(8, "Use at least 8 characters for your password"),
});

export async function register(_: FormState, form: FormData): Promise<FormState> {
  const parsed = registerSchema.safeParse(Object.fromEntries(form));
  if (!parsed.success) return { error: parsed.error.issues[0].message };
  const { name, email, password } = parsed.data;
  const [exists] = await db.select({ id: customers.id }).from(customers).where(eq(customers.email, email));
  if (exists) return { error: "An account with this email already exists. Sign in instead." };
  const [c] = await db.insert(customers).values({ name, email, passwordHash: await bcrypt.hash(password, 10) }).returning();
  await attachCartToCustomer(c.id);
  await startSession(c.id);
  redirect(safeNext(form.get("next")));
}

export async function login(_: FormState, form: FormData): Promise<FormState> {
  const email = String(form.get("email") ?? "").trim().toLowerCase();
  const password = String(form.get("password") ?? "");
  const [c] = await db.select().from(customers).where(eq(customers.email, email));
  if (!c || c.isDemo || !(await bcrypt.compare(password, c.passwordHash))) return { error: "Wrong email or password." };
  await db.update(customers).set({ lastLoginAt: new Date() }).where(eq(customers.id, c.id));
  await attachCartToCustomer(c.id);
  await startSession(c.id);
  redirect(safeNext(form.get("next")));
}

export async function logout() {
  await endSession();
  redirect("/");
}

function safeNext(next: FormDataEntryValue | null) {
  const n = String(next ?? "");
  return n.startsWith("/") && !n.startsWith("//") ? n : "/account";
}

// ---------------------------------------------------------------- orders
async function ownOrder(orderNumber: string) {
  const customer = await currentCustomer();
  const detail = await orderDetail(orderNumber);
  if (!customer || !detail || detail.order.customerId !== customer.id) throw new Error("Order not found.");
  return { customer, ...detail };
}

export async function cancelMyOrder(orderNumber: string): Promise<FormState> {
  try {
    const { order } = await ownOrder(orderNumber);
    await cancelOrder(order, "customer");
  } catch (e) {
    return { error: e instanceof Error ? e.message : "Couldn't cancel this order." };
  }
  revalidatePath(`/account/orders/${orderNumber}`);
  return { ok: "Your order has been cancelled." };
}

export async function returnItem(_: FormState, form: FormData): Promise<FormState> {
  const orderNumber = String(form.get("orderNumber"));
  const itemId = Number(form.get("itemId"));
  const reason = String(form.get("reason"));
  const method = form.get("method") === "dropoff" ? "dropoff" : "pickup";
  if (!RETURN_REASONS.includes(reason)) return { error: "Choose a reason for the return." };
  try {
    const { order } = await ownOrder(orderNumber);
    const [item] = await db.select().from(orderItems).where(and(eq(orderItems.id, itemId), eq(orderItems.orderId, order.id)));
    if (!item) return { error: "Item not found." };
    const r = await requestReturn(order, item, reason, method, String(form.get("details") ?? "") || null, "store");
    revalidatePath(`/account/orders/${orderNumber}`);
    return { ok: `Return ${r.returnNumber} requested. ${method === "pickup" ? "A pickup will be scheduled within 1-2 business days." : "Drop the parcel at any courier drop-off centre with your Return ID."}` };
  } catch (e) {
    return { error: e instanceof Error ? e.message : "Couldn't start the return." };
  }
}

