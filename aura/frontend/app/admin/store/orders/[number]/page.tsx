"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import StatusBadge from "@/components/admin/StatusBadge";
import { getStoreOrder, updateStoreOrder } from "@/lib/api";

interface Detail {
  order: Record<string, string | number | boolean | null>;
  items: { id: number; product_name: string; color: string; size: string; quantity: number; unit_price: number; final_sale: boolean }[];
  events: { status: string; note: string | null; actor: string; created_at: string }[];
  returns: { return_number: string; order_item_id: number; reason: string; method: string; status: string; source: string }[];
  nextStatuses: string[];
}

const fmt = (s: string) => new Date(s).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });

export default function StoreOrderPage() {
  const { number } = useParams<{ number: string }>();
  const [d, setD] = useState<Detail | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { getStoreOrder(number).then(setD).catch(() => toast.error("Order not found")); }, [number]);

  async function move(status: string) {
    if (status === "Cancelled" && !confirm("Cancel this order and put the stock back?")) return;
    setBusy(true);
    try {
      setD(await updateStoreOrder(number, status));
      toast.success(`Order moved to ${status}`);
    } catch (e: unknown) {
      toast.error((e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "Update failed");
    } finally {
      setBusy(false);
    }
  }

  if (!d) return <div className="text-sm text-gray-400">Loading…</div>;
  const o = d.order;
  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <Link href="/admin/store/orders" className="text-sm text-gray-500 hover:text-gray-800">← Orders</Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold font-mono">{String(o.order_number)}</h1>
          <p className="text-sm text-gray-500">Placed {fmt(String(o.placed_at))}{o.is_demo ? " · demo order" : ""}</p>
        </div>
        <StatusBadge status={String(o.status)} />
      </div>

      {d.nextStatuses.length > 0 && (
        <div className="bg-orange-50 border border-orange-100 rounded-xl p-4 flex flex-wrap items-center gap-3">
          <p className="text-sm text-orange-900 flex-1">Fulfilment: move this order to the next step. Dispatching assigns a courier and tracking number.</p>
          {d.nextStatuses.map((s) => (
            <button key={s} disabled={busy} onClick={() => move(s)}
              className={`px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50 ${s === "Cancelled" ? "border border-red-300 text-red-600 bg-white" : "bg-orange-500 text-white"}`}>
              {s === "Cancelled" ? "Cancel order" : `Mark ${s}`}
            </button>
          ))}
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-4 text-sm">
        <Box title="Customer">{String(o.name)}<br /><span className="text-gray-500">{String(o.email)}<br />{String(o.phone)}</span></Box>
        <Box title="Delivery">{String(o.address)}, {String(o.city)}<br /><span className="text-gray-500 capitalize">{String(o.shipping_method).replace("_", "-")}</span></Box>
        <Box title="Payment">Cash on delivery<br /><span className="font-semibold">Rs. {Number(o.total).toLocaleString("en-PK")}</span>
          {o.tracking_number ? <><br /><span className="text-gray-500">{String(o.courier)} {String(o.tracking_number)}</span></> : null}</Box>
      </div>

      <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
        <h2 className="font-semibold mb-3">Items</h2>
        <table className="w-full text-sm">
          <tbody>
            {d.items.map((i) => {
              const r = d.returns.find((x) => x.order_item_id === i.id);
              return (
                <tr key={i.id} className="border-t border-gray-100">
                  <td className="py-2">{i.product_name} <span className="text-gray-400">· {i.color} · {i.size} · ×{i.quantity}</span>
                    {i.final_sale && <span className="ml-2 text-[10px] uppercase bg-gray-100 px-1.5 rounded">final sale</span>}
                    {r && <div className="text-xs text-purple-700">Return {r.return_number}: {r.status} · {r.reason} · {r.source === "aura_chat" ? "started in AURA chat" : "started on the website"}</div>}
                  </td>
                  <td className="py-2 text-right">Rs. {(i.unit_price * i.quantity).toLocaleString("en-PK")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
        <h2 className="font-semibold mb-3">Timeline</h2>
        <ol className="border-l-2 border-gray-200 pl-4 space-y-3 text-sm">
          {[...d.events].reverse().map((e, i) => (
            <li key={i}>
              <p className="font-medium">{e.status}</p>
              <p className="text-xs text-gray-500">{fmt(e.created_at)} · {e.actor}{e.note ? ` · ${e.note}` : ""}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function Box({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <p className="text-xs uppercase font-semibold text-gray-400 mb-2">{title}</p>
      {children}
    </div>
  );
}
