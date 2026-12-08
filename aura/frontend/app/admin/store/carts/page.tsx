"use client";
import { useEffect, useState } from "react";
import StoreNav from "@/components/admin/StoreNav";
import { listAbandonedCarts, listLowStock } from "@/lib/api";
import { useRealOnly } from "@/lib/realOnly";

interface Cart { id: string; updated_at: string; reminded_at: string | null; is_demo: boolean; name: string | null; email: string | null; lines: number; value: number; items: string }
interface Low { name: string; sku: string; color: string; size: string; stock: number }

export default function AbandonedCartsPage() {
  const [realOnly] = useRealOnly();
  const [carts, setCarts] = useState<Cart[] | null>(null);
  const [low, setLow] = useState<Low[]>([]);

  useEffect(() => { listAbandonedCarts(realOnly).then(setCarts).catch(() => setCarts([])); }, [realOnly]);
  useEffect(() => { listLowStock().then(setLow).catch(() => setLow([])); }, []);

  const total = carts?.reduce((s, c) => s + Number(c.value), 0) ?? 0;
  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <StoreNav title="Abandoned carts"
        subtitle="Bags left for over an hour. When a signed-in shopper comes back and opens the chat, AURA reminds them once a day." />
      <p className="text-sm text-gray-600">{carts ? <>{carts.length} carts · <span className="font-semibold">Rs. {total.toLocaleString("en-PK")}</span> left in bags</> : "Loading…"}</p>
      <div className="bg-white rounded-xl border border-gray-100 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs uppercase text-gray-500">
            <tr>{["Shopper", "Items", "Value", "Last activity", "AURA reminder"].map((h) => <th key={h} className="text-left px-4 py-3 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody>
            {carts?.map((c) => (
              <tr key={c.id} className="border-t border-gray-100 align-top">
                <td className="px-4 py-3">{c.name ?? <span className="text-gray-400">Guest</span>}
                  {c.is_demo && <span className="ml-1 text-[10px] uppercase bg-gray-100 text-gray-500 px-1 rounded">demo</span>}
                  {c.email && <div className="text-xs text-gray-400">{c.email}</div>}</td>
                <td className="px-4 py-3 max-w-md">{c.items}</td>
                <td className="px-4 py-3 font-semibold whitespace-nowrap">Rs. {Number(c.value).toLocaleString("en-PK")}</td>
                <td className="px-4 py-3 whitespace-nowrap text-gray-500">{new Date(c.updated_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</td>
                <td className="px-4 py-3 text-xs">{c.reminded_at ? <span className="text-green-700">Reminded {new Date(c.reminded_at).toLocaleDateString()}</span> : <span className="text-gray-400">Not yet</span>}</td>
              </tr>
            ))}
            {carts && carts.length === 0 && <tr><td colSpan={5} className="px-4 py-10 text-center text-gray-400">No abandoned carts.</td></tr>}
          </tbody>
        </table>
      </div>

      <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
        <h2 className="font-semibold">Low stock</h2>
        <p className="text-xs text-gray-500 mb-3">Sizes with 3 or fewer left. AURA tells shoppers when a size is sold out or almost gone.</p>
        <div className="flex flex-wrap gap-2">
          {low.map((l) => (
            <span key={l.sku} className={`text-xs px-2.5 py-1 rounded-lg border ${l.stock === 0 ? "bg-red-50 border-red-100 text-red-700" : "bg-amber-50 border-amber-100 text-amber-800"}`}>
              {l.name} · {l.color} · {l.size}: <b>{l.stock}</b>
            </span>
          ))}
          {low.length === 0 && <span className="text-sm text-gray-400">Nothing low.</span>}
        </div>
      </section>
    </div>
  );
}
