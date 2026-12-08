import { redirect } from "next/navigation";
import { orderDetail, rememberGuestOrder } from "@/lib/store";

export const metadata = { title: "Track your order" };

async function lookup(form: FormData) {
  "use server";
  const number = String(form.get("order") ?? "").trim().toUpperCase();
  const phone = String(form.get("phone") ?? "").replace(/\D/g, "");
  const detail = number ? await orderDetail(number) : null;
  if (!detail || detail.order.phone.replace(/\D/g, "").slice(-10) !== phone.slice(-10) || phone.length < 10) {
    redirect("/track?error=1");
  }
  await rememberGuestOrder(detail.order.orderNumber);
  redirect(`/order/${detail.order.orderNumber}`);
}

export default async function TrackPage(props: PageProps<"/track">) {
  const { error } = await props.searchParams;
  return (
    <div className="mx-auto max-w-md px-4 py-16">
      <h1 className="font-display text-4xl font-extrabold">Track your order</h1>
      <p className="text-muted mt-2 text-sm">Enter your order number (e.g. ORD-2026-000123) and the mobile number used at checkout.</p>
      <form action={lookup} className="mt-8 space-y-4">
        <div><label className="label" htmlFor="order">Order number</label><input id="order" name="order" required className="field" placeholder="ORD-2026-000123" /></div>
        <div><label className="label" htmlFor="phone">Mobile number</label><input id="phone" name="phone" required className="field" placeholder="0300 1234567" /></div>
        {error && <p className="text-sm text-sale">We couldn&apos;t find an order with those details.</p>}
        <button className="btn w-full">Track order</button>
      </form>
    </div>
  );
}
