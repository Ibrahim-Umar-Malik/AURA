"use client";
import { useEffect, useState } from "react";
import { peek, remember } from "@/lib/pageCache";
import toast from "react-hot-toast";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import StoreNav from "@/components/admin/StoreNav";
import { getStoreOverview } from "@/lib/api";
import { useRealOnly } from "@/lib/realOnly";

interface Overview {
  kpis: Record<string, number>;
  funnel: { viewed: number; added: number; checkout: number; purchased: number };
  byStatus: { status: string; count: number }[];
  daily: { date: string; orders: number; revenue: number }[];
  topProducts: { name: string; units: number; revenue: number }[];
  aura: Record<string, number>;
}

const rs = (n: number) => `Rs. ${Math.round(n).toLocaleString("en-PK")}`;

export default function StoreOverviewPage() {
  const [days, setDays] = useState(30);
  const [realOnly] = useRealOnly();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const key = `store:${days}:${realOnly}`;
    setData(peek<Overview>(key) ?? null);     // last numbers right away; refresh quietly
    getStoreOverview(days, realOnly)
      .then((d) => { setData(remember(key, d)); setError(null); })
      .catch((e) => {
        const msg = e?.response?.data?.detail ?? "Could not load store analytics";
        setError(msg);
        toast.error(msg);
      });
  }, [days, realOnly]);

  const k = data?.kpis;
  const f = data?.funnel;
  const a = data?.aura;
  const pct = (n: number, d: number) => (d ? `${Math.round((n / d) * 100)}%` : "—");

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <StoreNav
        title="Store analytics"
        subtitle={realOnly ? "Real visitors and customers only (demo data hidden)" : "All data, including seeded demo history"}
        right={
          <div className="flex gap-1 bg-white rounded-lg border border-gray-200 p-1">
            {[7, 30, 90].map((d) => (
              <button key={d} onClick={() => setDays(d)}
                className={`px-3 py-1.5 text-sm rounded-md ${days === d ? "bg-orange-500 text-white font-semibold" : "text-gray-500"}`}>
                {d} days
              </button>
            ))}
          </div>
        }
      />
      {error && <p className="text-sm text-red-600">{error}</p>}

      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <Kpi label="Revenue" value={k ? rs(k.revenue) : "—"} hint="excl. cancelled orders" />
        <Kpi label="Orders" value={k?.orders ?? "—"} hint={k ? `${k.cancelled} cancelled · ${k.delivered} delivered` : ""} />
        <Kpi label="Avg order value" value={k ? rs(k.aov) : "—"} />
        <Kpi label="Conversion rate" value={k ? `${k.conversionRate}%` : "—"} hint="visitors who bought" />
        <Kpi label="Cart abandonment" value={k ? `${k.abandonmentRate}%` : "—"} hint={k ? `${k.abandonedCarts} carts left > 1 h` : ""} warn />
        <Kpi label="Returns" value={k?.returns ?? "—"} hint={k ? `${k.returnRate}% of delivered · ${k.returnsViaAura} via AURA` : ""} />
      </div>

      <div className="grid xl:grid-cols-[2fr_1fr] gap-6">
        <Panel title="Orders per day" subtitle="Bars show orders; hover for revenue">
          {data ? (
            data.daily.length ? (
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={data.daily}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f0f0f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d: string) => d.slice(5)} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={30} />
                  <Tooltip formatter={(v, name) => (name === "revenue" ? rs(Number(v)) : v)} />
                  <Bar dataKey="orders" fill="#f97316" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : <Empty />
          ) : <Loading />}
        </Panel>

        <Panel title="Purchase funnel" subtitle="Unique visitors at each step">
          {f ? (
            <div className="space-y-3">
              {([["Viewed a product", f.viewed], ["Added to bag", f.added], ["Started checkout", f.checkout], ["Purchased", f.purchased]] as const).map(([label, n]) => (
                <div key={label}>
                  <div className="flex justify-between text-sm"><span className="text-gray-600">{label}</span><span className="font-semibold">{n} <span className="text-gray-400 font-normal">{pct(n, f.viewed)}</span></span></div>
                  <div className="h-2 bg-gray-100 rounded-full mt-1"><div className="h-2 rounded-full bg-orange-500" style={{ width: f.viewed ? `${(n / f.viewed) * 100}%` : 0 }} /></div>
                </div>
              ))}
            </div>
          ) : <Loading />}
        </Panel>
      </div>

      <Panel title="AURA in the store" subtitle="What the support assistant did for shoppers in this period">
        {a ? (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Mini label="Chats from the store" value={a.chats} />
            <Mini label="…from signed-in shoppers" value={a.signed_in_chats} hint={pct(a.signed_in_chats, a.chats)} />
            <Mini label="Order look-ups" value={a.order_lookups} />
            <Mini label="Stock / product searches" value={a.product_searches} />
            <Mini label="Returns started in chat" value={a.returns_created} />
            <Mini label="Abandoned-bag reminders" value={a.cart_nudges} />
            <Mini label="Orders within 24 h of a chat" value={a.assistedOrders} />
            <Mini label="Escalated / flagged chats" value={a.escalated} />
          </div>
        ) : <Loading />}
      </Panel>

      <div className="grid xl:grid-cols-2 gap-6">
        <Panel title="Best sellers" subtitle="Units sold">
          {data ? (data.topProducts.length ? (
            <table className="w-full text-sm">
              <tbody>
                {data.topProducts.map((p) => (
                  <tr key={p.name} className="border-t border-gray-100">
                    <td className="py-2">{p.name}</td><td className="py-2 text-right font-semibold">{p.units}</td>
                    <td className="py-2 text-right text-gray-500">{rs(p.revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Empty />) : <Loading />}
        </Panel>
        <Panel title="Orders by status">
          {data ? (data.byStatus.length ? (
            <div className="flex flex-wrap gap-2">
              {data.byStatus.map((s) => (
                <span key={s.status} className="px-3 py-1.5 rounded-lg bg-gray-50 border border-gray-100 text-sm">
                  {s.status} <span className="font-semibold">{s.count}</span>
                </span>
              ))}
            </div>
          ) : <Empty />) : <Loading />}
        </Panel>
      </div>
    </div>
  );
}

function Kpi({ label, value, hint, warn }: { label: string; value: string | number; hint?: string; warn?: boolean }) {
  return (
    <div className="bg-white rounded-xl border border-gray-100 shadow-sm p-4">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${warn ? "text-amber-600" : "text-gray-900"}`}>{value}</p>
      {hint && <p className="text-[11px] text-gray-400 mt-1">{hint}</p>}
    </div>
  );
}

function Mini({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <div className="rounded-lg bg-gray-50 p-3">
      <p className="text-xl font-bold text-gray-900">{value ?? 0} {hint && <span className="text-xs font-normal text-gray-400">{hint}</span>}</p>
      <p className="text-xs text-gray-500 mt-0.5">{label}</p>
    </div>
  );
}

function Panel({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-gray-100 shadow-sm p-5">
      <h2 className="text-base font-semibold text-gray-800">{title}</h2>
      {subtitle && <p className="text-xs text-gray-500 mb-4">{subtitle}</p>}
      {!subtitle && <div className="mb-3" />}
      {children}
    </section>
  );
}

const Loading = () => <div className="h-24 flex items-center justify-center text-sm text-gray-400">Loading…</div>;
const Empty = () => <div className="h-24 flex items-center justify-center text-sm text-gray-400">No data for this period yet.</div>;
