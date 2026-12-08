"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import StoreNav from "@/components/admin/StoreNav";
import { listStoreReturns, updateStoreReturn } from "@/lib/api";
import { useRealOnly } from "@/lib/realOnly";

interface Row {
  return_number: string; status: string; reason: string; method: string; source: string; created_at: string; is_demo: boolean;
  order_number: string; name: string; product_name: string; color: string; size: string; next: string[];
}

export default function ReturnsPage() {
  const [realOnly] = useRealOnly();
  const [rows, setRows] = useState<Row[] | null>(null);

  useEffect(() => { listStoreReturns(realOnly).then(setRows).catch(() => setRows([])); }, [realOnly]);

  async function move(r: Row, status: string) {
    try {
      const res = await updateStoreReturn(r.return_number, status);
      setRows((prev) => prev?.map((x) => (x.return_number === r.return_number ? { ...x, status: res.status, next: res.next } : x)) ?? null);
    } catch {
      toast.error("Update failed");
    }
  }

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <StoreNav title="Returns" subtitle="Returns started on the website or in a chat with AURA. Customers see these stages on their order page." />
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr>{["Return", "Item", "Customer", "Reason", "Started", "Status", "Next step"].map((h) => <th key={h} className="text-left px-4 py-3 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {rows?.map((r) => (
              <tr key={r.return_number} className="border-t border-gray-100 align-top">
                <td className="px-4 py-3 font-mono">{r.return_number}
                  <div className="text-xs"><Link href={`/admin/store/orders/${r.order_number}`} className="text-orange-600 hover:underline">{r.order_number}</Link></div>
                </td>
                <td className="px-4 py-3">{r.product_name}<div className="text-xs text-gray-400">{r.color} · {r.size} · {r.method === "pickup" ? "home pickup" : "drop-off"}</div></td>
                <td className="px-4 py-3">{r.name}{r.is_demo && <span className="ml-1 text-[10px] uppercase bg-gray-100 text-gray-500 px-1 rounded">demo</span>}</td>
                <td className="px-4 py-3">{r.reason}</td>
                <td className="px-4 py-3 whitespace-nowrap">
                  {r.source === "aura_chat" ? <span className="text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full">AURA chat</span> : <span className="text-xs text-gray-500">Website</span>}
                  <div className="text-xs text-gray-400 mt-1">{new Date(r.created_at).toLocaleDateString()}</div>
                </td>
                <td className="px-4 py-3">{r.status}</td>
                <td className="px-4 py-3 space-x-1 whitespace-nowrap">
                  {r.next.map((s) => (
                    <button key={s} onClick={() => move(r, s)}
                      className={`text-xs px-2.5 py-1 rounded-lg ${s === "Rejected" ? "border border-red-200 text-red-600" : "bg-gray-900 text-white"}`}>{s}</button>
                  ))}
                </td>
              </tr>
            ))}
            {rows && rows.length === 0 && <tr><td colSpan={7} className="px-4 py-10 text-center text-gray-400">No returns yet.</td></tr>}
            {!rows && <tr><td colSpan={7} className="px-4 py-10 text-center text-gray-400">Loading…</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
