import Link from "next/link";
import GarmentArt from "./GarmentArt";
import { formatPrice } from "@/lib/policy";
import type { ProductCardData } from "@/lib/store";

export default function ProductCard({ p }: { p: ProductCardData }) {
  const first = p.colors[0];
  const off = p.compareAtPrice ? Math.round((1 - p.price / p.compareAtPrice) * 100) : 0;
  return (
    <Link href={`/product/${p.slug}`} className="group block">
      <div className="relative aspect-[5/6] bg-mist overflow-hidden">
        <GarmentArt garment={p.garment} color={first?.hex ?? "#999"} label={p.name}
          className="absolute inset-0 m-auto h-[82%] w-[82%] transition-transform duration-300 group-hover:scale-105" />
        <div className="absolute top-2 left-2 flex gap-1">
          {p.isNew && <span className="bg-white text-[10px] font-bold uppercase tracking-wider px-2 py-1">New</span>}
          {off > 0 && <span className="bg-sale text-white text-[10px] font-bold uppercase tracking-wider px-2 py-1">-{off}%</span>}
        </div>
        {!p.inStock && <span className="absolute bottom-2 left-2 bg-ink text-white text-[10px] font-bold uppercase px-2 py-1">Sold out</span>}
      </div>
      <div className="pt-3">
        <p className="text-[11px] uppercase tracking-wider text-muted">{p.categoryName}</p>
        <h3 className="text-sm font-medium mt-0.5 group-hover:underline underline-offset-2">{p.name}</h3>
        <p className="text-sm mt-1">
          <span className={p.compareAtPrice ? "text-sale font-semibold" : "font-semibold"}>{formatPrice(p.price)}</span>
          {p.compareAtPrice && <span className="ml-2 text-muted line-through">{formatPrice(p.compareAtPrice)}</span>}
        </p>
        <div className="flex gap-1.5 mt-2">
          {p.colors.slice(0, 5).map((c) => (
            <span key={c.name} title={c.name} className="w-3.5 h-3.5 rounded-full border border-black/15" style={{ background: c.hex }} />
          ))}
          {p.colors.length > 5 && <span className="text-[11px] text-muted">+{p.colors.length - 5}</span>}
        </div>
      </div>
    </Link>
  );
}
