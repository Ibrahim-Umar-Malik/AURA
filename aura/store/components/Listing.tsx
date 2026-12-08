import Link from "next/link";
import ProductCard from "./ProductCard";
import { categoriesFor, filterOptions, listProducts, type ListFilters } from "@/lib/store";

type Params = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v) || undefined;

/** Product grid with category / size / colour filters and sorting, driven by the URL. */
export default async function Listing({ title, subtitle, base, department, params, preset, empty }: {
  title: string; subtitle?: string; base: string; department?: string; params: Params; preset?: Partial<ListFilters>;
  empty?: boolean;   // search page before a query: show filters but no products
}) {
  const f: ListFilters = {
    department, category: one(params.cat), size: one(params.size), color: one(params.color),
    sort: one(params.sort), q: one(params.q), ...preset,
  };
  const [items, cats, opts] = await Promise.all([
    empty ? Promise.resolve([]) : listProducts(f), department ? categoriesFor(department) : Promise.resolve([]), filterOptions(department),
  ]);
  const href = (patch: Record<string, string | undefined>) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries({ cat: f.category, size: f.size, color: f.color, sort: f.sort, q: f.q, ...patch })) {
      if (v) q.set(k, v);
    }
    const s = q.toString();
    return s ? `${base}?${s}` : base;
  };
  const chip = (active: boolean) =>
    `px-3 py-1.5 text-xs border ${active ? "bg-ink text-white border-ink" : "border-line hover:border-ink"}`;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10">
      <p className="eyebrow">AURA Wear</p>
      <h1 className="font-display text-4xl md:text-5xl font-extrabold mt-2">{title}</h1>
      {subtitle && <p className="text-muted mt-2">{subtitle}</p>}

      <div className="mt-8 space-y-3">
        {cats.length > 0 && (
          <div className="flex flex-wrap gap-2">
            <Link href={href({ cat: undefined })} className={chip(!f.category)}>All</Link>
            {cats.map((c) => <Link key={c.slug} href={href({ cat: c.slug })} className={chip(f.category === c.slug)}>{c.name}</Link>)}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <span className="eyebrow mr-1">Size</span>
          {opts.sizes.slice(0, 16).map((s) => (
            <Link key={s} href={href({ size: f.size === s ? undefined : s })} className={chip(f.size === s)}>{s}</Link>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="eyebrow mr-1">Colour</span>
          {opts.colors.map((c) => (
            <Link key={c.name} href={href({ color: f.color === c.name ? undefined : c.name })} title={c.name}
              className={`w-7 h-7 rounded-full border-2 ${f.color === c.name ? "border-ink" : "border-transparent"}`}>
              <span className="block w-full h-full rounded-full border border-black/15" style={{ background: c.hex }} />
            </Link>
          ))}
        </div>
      </div>

      <div className="flex items-center justify-between mt-8 mb-6 border-t border-line pt-4">
        <p className="text-sm text-muted">{items.length} {items.length === 1 ? "product" : "products"}</p>
        <div className="flex gap-3 text-sm">
          {[["", "Newest"], ["popular", "Popular"], ["price-asc", "Price ↑"], ["price-desc", "Price ↓"]].map(([v, l]) => (
            <Link key={v} href={href({ sort: v || undefined })}
              className={(f.sort ?? "") === v ? "font-semibold underline underline-offset-4" : "text-muted hover:text-ink"}>{l}</Link>
          ))}
        </div>
      </div>

      {items.length ? (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-x-4 gap-y-10">
          {items.map((p) => <ProductCard key={p.id} p={p} />)}
        </div>
      ) : (
        <div className="text-center py-24 border border-dashed border-line">
          <p className="font-semibold">Nothing matches those filters.</p>
          <Link href={base} className="text-sm underline mt-2 inline-block">Clear filters</Link>
        </div>
      )}
    </div>
  );
}
