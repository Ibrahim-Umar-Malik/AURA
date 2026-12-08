"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import StoreNav from "@/components/admin/StoreNav";
import { listStoreOrders } from "@/lib/api";
import { useRealOnly } from "@/lib/realOnly";
import StatusBadge from "@/components/admin/StatusBadge";

const STATUSES = ["Pending", "Confirmed", "Processing", "Dispatched", "Out for Delivery", "Delivered", "Cancelled", "Return Requested"];

interface Row { order_number: string; name: string; email: string; city: string; status: string; total: number; placed_at: string; items: number; is_demo: boolean }

export default function StoreOrdersPage() {
  const [realOnly] = useRealOnly();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ total: number; orders: Row[] } | null>(null);

  useEffect(() => {
    listStoreOrders({ status: status || undefined, q: search || undefined, realOnly, page }).then(setData).catch(() => setData({ total: 0, orders: [] }));
  }, [status, search, realOnly, page]);

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <StoreNav title="Orders" subtitle="Move orders through fulfilment here; customers see each step on their order page and AURA reports it in chat." />
      <div className="flex flex-wrap gap-2 items-center">
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="px-3 py-2 border border-gray-200 rounded-lg text-sm bg-white">
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <form onSubmit={(e) => { e.preventDefault(); setSearch(q); setPage(1); }} className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Order number, name, email or phone"
            className="w-72 px-3 py-2 border border-gray-200 rounded-lg text-sm" />
          <button className="px-3 py-2 text-sm rounded-lg bg-gray-900 text-white">Search</button>
        </form>
        <span className="text-sm text-gray-500 ml-auto">{data ? `${data.total} orders` : "Loading…"}</span>
      </div>
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr>{["Order", "Customer", "City", "Items", "Total", "Status", "Placed"].map((h) => <th key={h} className="text-left px-4 py-3 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {data?.orders.map((o) => (
              <tr key={o.order_number} className="border-t border-gray-100 hover:bg-orange-50/40">
                <td className="px-4 py-3">
                  <Link href={`/admin/store/orders/${o.order_number}`} className="font-mono text-orange-600 hover:underline">{o.order_number}</Link>
                  {o.is_demo && <span className="ml-2 text-[10px] uppercase bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded">demo</span>}
                </td>
                <td className="px-4 py-3">{o.name}<div className="text-xs text-gray-400">{o.email}</div></td>
                <td className="px-4 py-3">{o.city}</td>
                <td className="px-4 py-3">{o.items}</td>
                <td className="px-4 py-3 font-semibold">Rs. {o.total.toLocaleString("en-PK")}</td>
                <td className="px-4 py-3"><StatusBadge status={o.status} /></td>
                <td className="px-4 py-3 text-gray-500 whitespace-nowrap">{new Date(o.placed_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</td>
              </tr>
            ))}
            {data && data.orders.length === 0 && <tr><td colSpan={7} className="px-4 py-10 text-center text-gray-400">No orders match.</td></tr>}
          </tbody>
        </table>
      </div>
      {data && data.total > 25 && (
        <div className="flex gap-2 justify-end">
          <button disabled={page === 1} onClick={() => setPage(page - 1)} className="px-3 py-1.5 border rounded-lg text-sm disabled:opacity-40">Previous</button>
          <span className="px-2 py-1.5 text-sm text-gray-500">Page {page} of {Math.ceil(data.total / 25)}</span>
          <button disabled={page * 25 >= data.total} onClick={() => setPage(page + 1)} className="px-3 py-1.5 border rounded-lg text-sm disabled:opacity-40">Next</button>
        </div>
      )}
    </div>
  );
}
