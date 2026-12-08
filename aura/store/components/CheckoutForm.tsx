"use client";
import { useActionState, useState } from "react";
import { checkout } from "@/app/actions";
import { formatPrice } from "@/lib/policy";

interface Option { key: string; label: string; days: string; cities: readonly string[] | null; fee: number }

export default function CheckoutForm({ cities, options, subtotal, defaults, items }: {
  cities: string[]; options: Option[]; subtotal: number;
  defaults: { name: string; email: string; phone: string; city: string; address: string };
  items: { id: number; name: string; detail: string; price: string }[];
}) {
  const [state, action, pending] = useActionState(checkout, undefined);
  const [city, setCity] = useState(defaults.city);
  const [method, setMethod] = useState("standard");
  const chosen = options.find((o) => o.key === method)!;
  const available = (o: Option) => !o.cities || o.cities.includes(city);
  const fee = available(chosen) ? chosen.fee : 0;

  return (
    <form action={action} className="grid lg:grid-cols-[1fr_380px] gap-10 mt-8">
      <div className="space-y-8">
        <section>
          <h2 className="font-semibold uppercase tracking-wide text-sm mb-4">Contact & delivery address</h2>
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2"><label className="label" htmlFor="name">Full name</label><input id="name" name="name" defaultValue={defaults.name} required className="field" autoComplete="name" /></div>
            <div><label className="label" htmlFor="email">Email</label><input id="email" name="email" type="email" defaultValue={defaults.email} required className="field" autoComplete="email" /></div>
            <div><label className="label" htmlFor="phone">Mobile number</label><input id="phone" name="phone" defaultValue={defaults.phone} required placeholder="0300 1234567" className="field" autoComplete="tel" /></div>
            <div>
              <label className="label" htmlFor="city">City</label>
              <select id="city" name="city" value={city} onChange={(e) => setCity(e.target.value)} required className="field">
                <option value="" disabled>Choose your city</option>
                {cities.map((c) => <option key={c}>{c}</option>)}
              </select>
            </div>
            <div className="sm:col-span-2"><label className="label" htmlFor="address">Street address</label><textarea id="address" name="address" rows={2} defaultValue={defaults.address} required className="field" autoComplete="street-address" /></div>
          </div>
        </section>
        <section>
          <h2 className="font-semibold uppercase tracking-wide text-sm mb-4">Delivery</h2>
          <div className="space-y-2">
            {options.map((o) => {
              const ok = available(o);
              return (
                <label key={o.key} className={`flex items-center gap-3 border p-4 ${method === o.key ? "border-ink" : "border-line"} ${ok ? "cursor-pointer" : "opacity-40"}`}>
                  <input type="radio" name="shippingMethod" value={o.key} checked={method === o.key} disabled={!ok} onChange={() => setMethod(o.key)} />
                  <span className="flex-1">
                    <span className="font-medium text-sm">{o.label}</span>
                    <span className="block text-xs text-muted">{o.days}{o.cities ? ` · ${o.cities.join(", ")} only` : ""}</span>
                  </span>
                  <span className="text-sm font-semibold">{o.fee === 0 ? "Free" : formatPrice(o.fee)}</span>
                </label>
              );
            })}
          </div>
        </section>
        <section>
          <h2 className="font-semibold uppercase tracking-wide text-sm mb-4">Payment</h2>
          <div className="border border-ink p-4 text-sm">
            <p className="font-medium">Cash on delivery</p>
            <p className="text-muted text-xs mt-1">Pay the rider when your order arrives. This is a demo store, so no online payments are taken.</p>
          </div>
        </section>
      </div>
      <aside className="bg-mist p-6 h-fit lg:sticky lg:top-24">
        <h2 className="font-semibold uppercase tracking-wide text-sm">Your order</h2>
        <ul className="mt-4 space-y-3 text-sm">
          {items.map((i) => (
            <li key={i.id} className="flex justify-between gap-3">
              <span><span className="block">{i.name}</span><span className="text-xs text-muted">{i.detail}</span></span>
              <span className="whitespace-nowrap">{i.price}</span>
            </li>
          ))}
        </ul>
        <dl className="mt-5 pt-4 border-t border-line space-y-2 text-sm">
          <div className="flex justify-between"><dt>Subtotal</dt><dd>{formatPrice(subtotal)}</dd></div>
          <div className="flex justify-between"><dt>{chosen.label}</dt><dd>{fee === 0 ? "Free" : formatPrice(fee)}</dd></div>
        </dl>
        <div className="flex justify-between font-semibold mt-4 pt-4 border-t border-line">
          <span>Total</span><span>{formatPrice(subtotal + fee)}</span>
        </div>
        {state?.error && <p className="text-sm text-sale mt-4" role="alert">{state.error}</p>}
        <button className="btn w-full mt-6" disabled={pending}>{pending ? "Placing order…" : "Place order"}</button>
        <p className="text-[11px] text-muted mt-3">
          By placing this order you agree that your order details are stored and can be viewed by our support assistant AURA when you ask about them.
        </p>
      </aside>
    </form>
  );
}
