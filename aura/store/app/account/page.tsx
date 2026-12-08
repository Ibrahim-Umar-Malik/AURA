import Link from "next/link";
import { redirect } from "next/navigation";
import { logout } from "@/app/actions";
import { formatPrice } from "@/lib/policy";
import { currentCustomer } from "@/lib/session";
import { ordersForCustomer } from "@/lib/store";

export const metadata = { title: "My account" };

export default async function AccountPage() {
  const customer = await currentCustomer();
  if (!customer) redirect("/login?next=/account");
  const orders = await ordersForCustomer(customer.id);
  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <div className="flex flex-wrap justify-between items-end gap-4">
        <div>
          <p className="eyebrow">My account</p>
          <h1 className="font-display text-4xl font-extrabold">Hi, {customer.name.split(" ")[0]}</h1>
          <p className="text-sm text-muted mt-1">{customer.email}</p>
        </div>
        <form action={logout}><button className="btn btn-outline !h-10">Sign out</button></form>
      </div>
      <h2 className="font-semibold uppercase tracking-wide text-sm mt-12 mb-4">My orders</h2>
      {orders.length === 0 ? (
        <p className="text-muted text-sm">No orders yet. <Link href="/shop/new" className="underline">Start shopping</Link></p>
      ) : (
        <ul className="divide-y divide-line border-y border-line">
          {orders.map((o) => (
            <li key={o.id}>
              <Link href={`/account/orders/${o.orderNumber}`} className="py-4 flex flex-wrap justify-between gap-3 hover:bg-mist px-2 -mx-2">
                <span>
                  <span className="font-medium">{o.orderNumber}</span>
                  <span className="block text-xs text-muted">{o.placedAt.toLocaleDateString("en-PK", { dateStyle: "medium", timeZone: "Asia/Karachi" })}</span>
                </span>
                <span className="text-sm">{o.status}</span>
                <span className="text-sm font-semibold">{formatPrice(o.total)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
