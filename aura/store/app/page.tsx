import Link from "next/link";
import GarmentArt from "@/components/GarmentArt";
import ProductCard from "@/components/ProductCard";
import { listProducts } from "@/lib/store";

const TILES = [
  { href: "/shop/men", title: "Men", garment: "jacket", color: "#1e2a44", bg: "#e9ecf2" },
  { href: "/shop/women", title: "Women", garment: "dress", color: "#a3b49a", bg: "#eef1ea" },
  { href: "/shop/kids", title: "Kids", garment: "hoodie", color: "#cf9b2e", bg: "#f7efdc" },
  { href: "/shop/juniors", title: "Juniors", garment: "tee-graphic", color: "#6b1f2a", bg: "#f3e6e7" },
];

export default async function Home() {
  const [fresh, popular, sale] = await Promise.all([
    listProducts({ isNew: true, limit: 8 }),
    listProducts({ sort: "popular", limit: 8 }),
    listProducts({ sale: true, limit: 4 }),
  ]);
  return (
    <>
      {/* hero */}
      <section className="bg-mist">
        <div className="mx-auto max-w-7xl px-4 py-14 md:py-20 grid md:grid-cols-2 gap-10 items-center">
          <div>
            <p className="eyebrow">Winter Edit 2026</p>
            <h1 className="font-display text-5xl md:text-7xl font-extrabold leading-[0.95] mt-4 tracking-tight">
              Layers for<br />cold mornings.
            </h1>
            <p className="mt-6 text-muted max-w-md">
              Puffers, fleece and heavyweight basics built for Pakistani winters. Free delivery on orders over Rs. 2,000.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/shop/men" className="btn">Shop men</Link>
              <Link href="/shop/women" className="btn btn-outline">Shop women</Link>
            </div>
          </div>
          <div className="relative h-80 md:h-[420px]">
            <GarmentArt garment="jacket-puffer" color="#5b6236" className="absolute left-0 top-4 h-[85%]" />
            <GarmentArt garment="hoodie" color="#e8590c" className="absolute right-0 bottom-0 h-[70%]" />
          </div>
        </div>
      </section>

      {/* departments */}
      <section className="mx-auto max-w-7xl px-4 mt-14 grid grid-cols-2 md:grid-cols-4 gap-4">
        {TILES.map((t) => (
          <Link key={t.href} href={t.href} className="group relative aspect-[4/5] overflow-hidden" style={{ background: t.bg }}>
            <GarmentArt garment={t.garment} color={t.color} className="absolute inset-0 m-auto h-3/4 transition-transform group-hover:scale-105" />
            <span className="absolute left-4 bottom-4 font-display text-2xl font-extrabold">{t.title}</span>
          </Link>
        ))}
      </section>

      <Rail title="New in" href="/shop/new" products={fresh} />
      <Rail title="Best sellers" href="/shop/men?sort=popular" products={popular} />

      {/* sale banner */}
      <section className="mx-auto max-w-7xl px-4 mt-16">
        <div className="bg-ink text-white grid md:grid-cols-[1fr_2fr] gap-8 p-8 md:p-12">
          <div>
            <p className="eyebrow !text-white/60">Limited time</p>
            <h2 className="font-display text-4xl font-extrabold mt-3">Up to 30% off</h2>
            <p className="text-white/70 mt-3 text-sm">Selected tees, hoodies, denim and dresses while stocks last.</p>
            <Link href="/shop/sale" className="btn !bg-white !text-ink mt-6">Shop the sale</Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 [&_*]:!text-white">
            {sale.map((p) => <ProductCard key={p.id} p={p} />)}
          </div>
        </div>
      </section>

      {/* service strip */}
      <section className="mx-auto max-w-7xl px-4 mt-16 grid sm:grid-cols-3 gap-6 text-sm">
        {[
          ["Free delivery over Rs. 2,000", "Standard delivery in 4-7 business days nationwide."],
          ["7-day returns", "Free home pickup or drop-off. See the returns policy."],
          ["Help any time", "Ask AURA, our assistant, about orders, sizes and returns."],
        ].map(([t, d]) => (
          <div key={t} className="border border-line p-5">
            <p className="font-semibold">{t}</p>
            <p className="text-muted mt-1">{d}</p>
          </div>
        ))}
      </section>
    </>
  );
}

function Rail({ title, href, products }: { title: string; href: string; products: Awaited<ReturnType<typeof listProducts>> }) {
  return (
    <section className="mx-auto max-w-7xl px-4 mt-16">
      <div className="flex items-end justify-between mb-6">
        <h2 className="font-display text-3xl font-extrabold">{title}</h2>
        <Link href={href} className="text-sm font-semibold underline underline-offset-4">View all</Link>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-x-4 gap-y-8">
        {products.map((p) => <ProductCard key={p.id} p={p} />)}
      </div>
    </section>
  );
}
