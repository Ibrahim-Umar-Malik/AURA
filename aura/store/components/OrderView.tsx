import { formatPrice, SHIPPING } from "@/lib/policy";
import { canCancel, canReturn, orderDetail, returnDeadline } from "@/lib/store";
import OrderActions from "./OrderActions";

const FLOW = ["Pending", "Confirmed", "Processing", "Dispatched", "Out for Delivery", "Delivered"];
const fmt = (d: Date) => d.toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Karachi" });

export default function OrderView({ detail, owner }: { detail: NonNullable<Awaited<ReturnType<typeof orderDetail>>>; owner: boolean }) {
  const { order: o, items, timeline, returns } = detail;
  const reachedIndex = Math.max(...timeline.map((t) => FLOW.indexOf(t.status)), FLOW.indexOf(o.status));
  const deadline = returnDeadline(o);
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap justify-between gap-4">
        <div>
          <p className="eyebrow">Order</p>
          <h1 className="font-display text-3xl md:text-4xl font-extrabold">{o.orderNumber}</h1>
          <p className="text-sm text-muted mt-1">Placed {fmt(o.placedAt)}</p>
        </div>
        <span className={`self-start px-3 py-1.5 text-sm font-semibold ${o.status === "Cancelled" ? "bg-sale/10 text-sale" : o.status === "Delivered" ? "bg-green-100 text-green-800" : "bg-mist"}`}>
          {o.status}
        </span>
      </div>

      {o.status !== "Cancelled" && (
        <ol className="grid grid-cols-6 gap-1" aria-label="Delivery progress">
          {FLOW.map((s, i) => (
            <li key={s} className="text-center">
              <div className={`h-1.5 ${i <= reachedIndex ? "bg-ink" : "bg-line"}`} />
              <p className={`text-[10px] sm:text-xs mt-2 ${i <= reachedIndex ? "font-semibold" : "text-muted"}`}>{s}</p>
            </li>
          ))}
        </ol>
      )}

      <div className="grid md:grid-cols-3 gap-6 text-sm">
        <div className="border border-line p-4">
          <p className="eyebrow mb-2">Delivery</p>
          <p>{o.name}</p><p className="text-muted">{o.address}, {o.city}</p><p className="text-muted">{o.phone}</p>
          <p className="mt-2">{SHIPPING[o.shippingMethod as keyof typeof SHIPPING]?.label} · {SHIPPING[o.shippingMethod as keyof typeof SHIPPING]?.days}</p>
        </div>
        <div className="border border-line p-4">
          <p className="eyebrow mb-2">Tracking</p>
          {o.trackingNumber
            ? <><p>{o.courier}</p><p className="font-mono">{o.trackingNumber}</p></>
            : <p className="text-muted">A tracking number appears once your order is dispatched.</p>}
        </div>
        <div className="border border-line p-4">
          <p className="eyebrow mb-2">Payment</p>
          <p>Cash on delivery</p>
          <p className="text-muted">Subtotal {formatPrice(o.subtotal)} · Delivery {o.shippingFee ? formatPrice(o.shippingFee) : "Free"}</p>
          <p className="font-semibold mt-1">Total {formatPrice(o.total)}</p>
        </div>
      </div>

      <section>
        <h2 className="font-semibold uppercase tracking-wide text-sm mb-3">Items</h2>
        <ul className="divide-y divide-line border-y border-line">
          {items.map((it) => {
            const ret = returns.find((r) => r.orderItemId === it.id);
            return (
              <li key={it.id} className="py-4 flex flex-wrap justify-between gap-3 text-sm">
                <div>
                  <p className="font-medium">{it.productName}</p>
                  <p className="text-muted">{it.color} · Size {it.size} · ×{it.quantity}</p>
                  {ret && <p className="mt-1 text-accent">Return {ret.returnNumber}: {ret.status}</p>}
                  {it.finalSale && <p className="text-xs text-muted">Final sale</p>}
                </div>
                <div className="text-right">
                  <p>{formatPrice(it.unitPrice * it.quantity)}</p>
                  {owner && canReturn(o, it, returns) && <OrderActions kind="return" orderNumber={o.orderNumber} itemId={it.id} />}
                </div>
              </li>
            );
          })}
        </ul>
        {deadline && o.status !== "Cancelled" && (
          <p className="text-xs text-muted mt-2">
            {deadline.getTime() > Date.now() ? `Returns accepted until ${fmt(deadline)}.` : "The 7-day return window for this order has closed."}
          </p>
        )}
      </section>

      <section>
        <h2 className="font-semibold uppercase tracking-wide text-sm mb-3">History</h2>
        <ol className="border-l-2 border-line pl-5 space-y-3 text-sm">
          {[...timeline].reverse().map((t) => (
            <li key={t.id}>
              <p className="font-medium">{t.status}</p>
              <p className="text-xs text-muted">{fmt(t.createdAt)}{t.note ? ` · ${t.note}` : ""}</p>
            </li>
          ))}
        </ol>
      </section>

      {owner && canCancel(o) && <OrderActions kind="cancel" orderNumber={o.orderNumber} />}
    </div>
  );
}
