import Link from "next/link";
import { redirect } from "next/navigation";
import CheckoutForm from "@/components/CheckoutForm";
import { CITIES, formatPrice, SHIPPING } from "@/lib/policy";
import { currentCustomer } from "@/lib/session";
import { getCart } from "@/lib/store";

export const metadata = { title: "Checkout" };

export default async function CheckoutPage() {
  const [{ lines, subtotal }, customer] = await Promise.all([getCart(), currentCustomer()]);
  if (!lines.length) redirect("/cart");
  const options = Object.entries(SHIPPING).map(([key, m]) => ({
    key, label: m.label, days: m.days, cities: m.cities, fee: m.freeAbove !== null && subtotal >= m.freeAbove ? 0 : m.fee,
  }));
  return (
    <div className="mx-auto max-w-6xl px-4 py-10">
      <h1 className="font-display text-4xl font-extrabold">Checkout</h1>
      {!customer && (
        <p className="text-sm mt-3 bg-mist px-4 py-3">
          Checking out as a guest. <Link href="/login?next=/checkout" className="underline font-semibold">Sign in</Link> to
          track orders in your account and let AURA look them up for you.
        </p>
      )}
      <CheckoutForm
        cities={CITIES}
        options={options}
        subtotal={subtotal}
        defaults={{ name: customer?.name ?? "", email: customer?.email ?? "", phone: customer?.phone ?? "", city: customer?.city ?? "", address: customer?.address ?? "" }}
        items={lines.map(({ item, v, p }) => ({ id: item.id, name: p.name, detail: `${v.color} · ${v.size} · ×${item.quantity}`, price: formatPrice(p.price * item.quantity) }))}
      />
    </div>
  );
}
