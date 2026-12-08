"use client";
import Link from "next/link";
import { useState } from "react";

export default function MobileMenu({ departments }: { departments: { slug: string; name: string }[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="md:hidden">
      <button onClick={() => setOpen(true)} aria-label="Open menu" className="p-1 -ml-1">
        <svg viewBox="0 0 24 24" className="w-6 h-6" fill="none" stroke="currentColor" strokeWidth={1.8}><path d="M3 6h18M3 12h18M3 18h18" /></svg>
      </button>
      {open && (
        <div className="fixed inset-0 z-50 bg-black/40" onClick={() => setOpen(false)}>
          <div className="absolute inset-y-0 left-0 w-72 bg-white p-6 flex flex-col gap-1" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setOpen(false)} className="self-end text-2xl leading-none mb-4" aria-label="Close menu">×</button>
            <form action="/search" className="mb-4" onSubmit={() => setOpen(false)}>
              <input name="q" placeholder="Search" className="field" aria-label="Search products" />
            </form>
            {departments.map((d) => (
              <Link key={d.slug} href={`/shop/${d.slug}`} onClick={() => setOpen(false)}
                className="py-3 border-b border-line font-semibold uppercase tracking-wide text-sm">{d.name}</Link>
            ))}
            <Link href="/shop/sale" onClick={() => setOpen(false)} className="py-3 border-b border-line font-semibold uppercase tracking-wide text-sm text-sale">Sale</Link>
            <Link href="/track" onClick={() => setOpen(false)} className="py-3 text-sm">Track an order</Link>
            <Link href="/help/contact" onClick={() => setOpen(false)} className="py-3 text-sm">Help & contact</Link>
          </div>
        </div>
      )}
    </div>
  );
}
