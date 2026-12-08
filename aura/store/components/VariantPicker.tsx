"use client";
import Link from "next/link";
import { useMemo, useState, useTransition } from "react";
import { addToCart } from "@/app/actions";
import GarmentArt from "./GarmentArt";

interface V { id: number; color: string; colorHex: string; size: string; stock: number; sku: string }

export default function VariantPicker({ product, variants, header, children }: {
  product: { id: number; name: string; garment: string };
  variants: V[];
  header: React.ReactNode;
  children: React.ReactNode;
}) {
  const colors = useMemo(() => [...new Map(variants.map((v) => [v.color, v.colorHex])).entries()], [variants]);
  const firstInStock = variants.find((v) => v.stock > 0);
  const [color, setColor] = useState(firstInStock?.color ?? colors[0][0]);
  const [size, setSize] = useState<string | null>(null);
  const [message, setMessage] = useState<{ ok?: string; error?: string } | null>(null);
  const [pending, start] = useTransition();

  const sizes = variants.filter((v) => v.color === color);
  const selected = sizes.find((v) => v.size === size) ?? null;
  const hex = colors.find(([c]) => c === color)?.[1] ?? "#999";

  function add() {
    if (!selected) { setMessage({ error: "Please choose a size." }); return; }
    start(async () => setMessage((await addToCart(selected.id)) ?? null));
  }

  return (
    <>
      <div className="bg-mist aspect-[5/6] md:sticky md:top-24 flex items-center justify-center">
        <GarmentArt garment={product.garment} color={hex} label={`${product.name} in ${color}`} className="h-[80%] w-[80%]" />
      </div>
      <div>
        {header}
        <div className="mt-8">
          <p className="label">Colour: <span className="font-normal normal-case tracking-normal">{color}</span></p>
          <div className="flex flex-wrap gap-2">
            {colors.map(([c, h]) => (
              <button key={c} onClick={() => { setColor(c); setSize(null); setMessage(null); }} title={c} aria-label={c}
                className={`w-9 h-9 rounded-full border-2 ${c === color ? "border-ink" : "border-transparent"}`}>
                <span className="block w-full h-full rounded-full border border-black/15" style={{ background: h }} />
              </button>
            ))}
          </div>
        </div>
        <div className="mt-6">
          <div className="flex justify-between items-baseline">
            <p className="label">Size</p>
            <Link href="/help/faq#sizes" className="text-xs underline underline-offset-2">Size guide</Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {sizes.map((v) => (
              <button key={v.id} disabled={v.stock === 0} onClick={() => { setSize(v.size); setMessage(null); }}
                className={`min-w-14 h-11 px-3 text-sm border ${v.size === size ? "bg-ink text-white border-ink" : "border-line hover:border-ink"} disabled:opacity-35 disabled:line-through disabled:hover:border-line`}>
                {v.size}
              </button>
            ))}
          </div>
          <p className="text-xs mt-3 h-4">
            {selected && (selected.stock <= 4
              ? <span className="text-sale font-semibold">Only {selected.stock} left in this size</span>
              : <span className="text-muted">In stock · SKU {selected.sku}</span>)}
          </p>
        </div>
        <button onClick={add} disabled={pending || !firstInStock} className="btn w-full mt-4">
          {!firstInStock ? "Sold out" : pending ? "Adding…" : "Add to bag"}
        </button>
        {message?.ok && (
          <p className="mt-3 text-sm flex justify-between bg-mist px-3 py-2">
            <span>✓ {message.ok}</span><Link href="/cart" className="font-semibold underline">View bag</Link>
          </p>
        )}
        {message?.error && <p className="mt-3 text-sm text-sale">{message.error}</p>}
        {children}
      </div>
    </>
  );
}
