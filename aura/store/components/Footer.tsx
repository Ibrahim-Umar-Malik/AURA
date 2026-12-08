import Link from "next/link";

const COLS = [
  { title: "Shop", links: [["Men", "/shop/men"], ["Women", "/shop/women"], ["Kids", "/shop/kids"], ["Juniors", "/shop/juniors"], ["Accessories", "/shop/accessories"], ["Sale", "/shop/sale"]] },
  { title: "Help", links: [["Track your order", "/track"], ["Shipping & delivery", "/help/shipping"], ["Returns & refunds", "/help/returns"], ["FAQ", "/help/faq"], ["Contact us", "/help/contact"]] },
  { title: "About", links: [["About AURA Wear", "/help/about"], ["Privacy notice", "/help/privacy"]] },
];

export default function Footer() {
  return (
    <footer className="bg-mist border-t border-line mt-20">
      <div className="mx-auto max-w-7xl px-4 py-14 grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <p className="font-display text-xl font-extrabold">AURA<span className="text-accent">.</span>WEAR</p>
          <p className="text-sm text-muted mt-3 max-w-xs">
            Everyday clothing, delivered across Pakistan. Questions? Our assistant AURA is in the bottom corner, day and night.
          </p>
        </div>
        {COLS.map((c) => (
          <div key={c.title}>
            <p className="eyebrow mb-4">{c.title}</p>
            <ul className="space-y-2 text-sm">
              {c.links.map(([label, href]) => <li key={href}><Link href={href} className="hover:text-accent">{label}</Link></li>)}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-line">
        <p className="mx-auto max-w-7xl px-4 py-5 text-xs text-muted">
          © 2026 AURA Wear: a demo store built for the AURA final-year project. Not a real retailer; no real payments are taken.
        </p>
      </div>
    </footer>
  );
}
