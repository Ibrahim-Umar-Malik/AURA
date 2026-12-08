import Link from "next/link";
import { notFound } from "next/navigation";
import ProductCard from "@/components/ProductCard";
import VariantPicker from "@/components/VariantPicker";
import { formatPrice, RETURN_WINDOW_DAYS } from "@/lib/policy";
import { getProduct, listProducts, track } from "@/lib/store";

export async function generateMetadata(props: PageProps<"/product/[slug]">) {
  const p = await getProduct((await props.params).slug);
  return { title: p?.name ?? "Product", description: p?.description };
}

export default async function ProductPage(props: PageProps<"/product/[slug]">) {
  const p = await getProduct((await props.params).slug);
  if (!p) notFound();
  await track("product_view", { productId: p.id });
  const related = (await listProducts({ category: p.category.slug, limit: 5 })).filter((r) => r.id !== p.id).slice(0, 4);
  const off = p.compareAtPrice ? Math.round((1 - p.price / p.compareAtPrice) * 100) : 0;

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <nav className="text-xs text-muted mb-6 flex gap-2">
        <Link href="/" className="hover:text-ink">Home</Link>/
        <Link href={`/shop/${p.department}`} className="hover:text-ink capitalize">{p.department}</Link>/
        <Link href={`/shop/${p.department}?cat=${p.category.slug}`} className="hover:text-ink">{p.category.name}</Link>
      </nav>
      <div className="grid md:grid-cols-2 gap-10 lg:gap-16">
        <VariantPicker
          product={{ id: p.id, name: p.name, garment: p.garment }}
          variants={p.variants.map((v) => ({ id: v.id, color: v.color, colorHex: v.colorHex, size: v.size, stock: v.stock, sku: v.sku }))}
          header={
            <div>
              {p.isNew && <p className="eyebrow !text-accent">New in</p>}
              <h1 className="font-display text-3xl md:text-4xl font-extrabold mt-1">{p.name}</h1>
              <p className="mt-3 text-xl">
                <span className={p.compareAtPrice ? "text-sale font-semibold" : "font-semibold"}>{formatPrice(p.price)}</span>
                {p.compareAtPrice && <><span className="ml-3 text-muted line-through text-base">{formatPrice(p.compareAtPrice)}</span>
                  <span className="ml-2 text-sm text-sale">-{off}%</span></>}
              </p>
              <p className="text-xs text-muted mt-1">Inclusive of all taxes · Cash on delivery available</p>
            </div>
          }
        >
          <div className="mt-8 space-y-5 text-sm">
            <p className="leading-relaxed">{p.description}</p>
            <dl className="grid grid-cols-[110px_1fr] gap-y-2 border-t border-line pt-5">
              {p.fit && <><dt className="text-muted">Fit</dt><dd>{p.fit}</dd></>}
              <dt className="text-muted">Material</dt><dd>{p.material}</dd>
              <dt className="text-muted">Care</dt><dd>{p.care}</dd>
              <dt className="text-muted">Returns</dt>
              <dd>{p.finalSale ? "Final sale: this item can't be returned." : `Free returns within ${RETURN_WINDOW_DAYS} days of delivery.`}</dd>
              <dt className="text-muted">Delivery</dt><dd>Standard 4-7 business days (free over Rs. 2,000). Express 1-2 days in major cities.</dd>
            </dl>
          </div>
        </VariantPicker>
      </div>

      {related.length > 0 && (
        <section className="mt-20">
          <h2 className="font-display text-2xl font-extrabold mb-6">You may also like</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-x-4 gap-y-8">{related.map((r) => <ProductCard key={r.id} p={r} />)}</div>
        </section>
      )}
    </div>
  );
}
