import Link from "next/link";
import { currentCustomer } from "@/lib/session";
import { DEPARTMENTS, getCart } from "@/lib/store";
import MobileMenu from "./MobileMenu";

export default async function Header() {
  const [customer, { count }] = await Promise.all([currentCustomer(), getCart()]);
  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-line">
      <div className="mx-auto max-w-7xl px-4 h-16 flex items-center gap-6">
        <MobileMenu departments={[...DEPARTMENTS]} />
        <Link href="/" className="font-display text-xl font-extrabold tracking-tight whitespace-nowrap">
          AURA<span className="text-accent">.</span>WEAR
        </Link>
        <nav className="hidden md:flex items-center gap-6 text-[13px] font-semibold tracking-wide uppercase">
          {DEPARTMENTS.map((d) => (
            <Link key={d.slug} href={`/shop/${d.slug}`} className="hover:text-accent">{d.name}</Link>
          ))}
          <Link href="/shop/sale" className="text-sale hover:opacity-80">Sale</Link>
        </nav>
        <form action="/search" className="ml-auto hidden sm:block">
          <input name="q" placeholder="Search" aria-label="Search products"
            className="h-9 w-44 lg:w-60 border border-line bg-mist px-3 text-sm focus:outline-none focus:border-ink" />
        </form>
        <div className="flex items-center gap-4 ml-auto sm:ml-0 text-sm">
          <Link href={customer ? "/account" : "/login"} className="flex items-center gap-1.5 hover:text-accent" aria-label="Account">
            <svg viewBox="0 0 24 24" className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={1.8}><circle cx="12" cy="8" r="4" /><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" /></svg>
            <span className="hidden lg:inline">{customer ? customer.name.split(" ")[0] : "Sign in"}</span>
          </Link>
          <Link href="/cart" className="relative flex items-center hover:text-accent" aria-label={`Bag, ${count} items`}>
            <svg viewBox="0 0 24 24" className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={1.8}><path d="M5 8h14l-1 13H6L5 8z" /><path d="M9 8V6a3 3 0 016 0v2" /></svg>
            {count > 0 && (
              <span className="absolute -top-2 -right-2.5 min-w-[18px] h-[18px] px-1 rounded-full bg-accent text-white text-[10px] font-bold flex items-center justify-center">{count}</span>
            )}
          </Link>
        </div>
      </div>
    </header>
  );
}
