import Link from "next/link";
import CartLineControls from "@/components/CartLineControls";
import GarmentArt from "@/components/GarmentArt";
import { startCheckout } from "@/app/actions";
import { formatPrice, SHIPPING } from "@/lib/policy";
import { getCart } from "@/lib/store";

export const metadata = { title: "Your bag" };

export default async function CartPage() {
  const { lines, subtotal, count } = await getCart();
  const toFree = SHIPPING.standard.freeAbove - subtotal;
  if (!lines.length) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-24 text-center">
        <h1 className="font-display text-4xl font-extrabold">Your bag is empty</h1>
        <p className="text-muted mt-3">Have a look around and find something you love.</p>
        <Link href="/shop/new" className="btn mt-8">Shop new in</Link>
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 grid lg:grid-cols-[1fr_360px] gap-10">
      <div>
        <h1 className="font-display text-4xl font-extrabold">Your bag <span className="text-muted text-2xl">({count})</span></h1>
        <ul className="mt-8 divide-y divide-line border-y border-line">
          {lines.map(({ item, v, p }) => (
            <li key={item.id} className="py-5 flex gap-4">
              <Link href={`/product/${p.slug}`} className="w-24 h-28 bg-mist flex-shrink-0 flex items-center justify-center">
                <GarmentArt garment={p.garment} color={v.colorHex} className="h-[85%]" />
              </Link>
              <div className="flex-1 min-w-0">
                <div className="flex justify-between gap-4">
                  <Link href={`/product/${p.slug}`} className="font-medium hover:underline">{p.name}</Link>
                  <p className="font-semibold whitespace-nowrap">{formatPrice(p.price * item.quantity)}</p>
                </div>
                <p className="text-sm text-muted mt-1">{v.color} · Size {v.size} · {formatPrice(p.price)} each</p>
                {v.stock < item.quantity && <p className="text-sm text-sale mt-1">Only {v.stock} left. Please reduce the quantity.</p>}
                {p.finalSale && <p className="text-xs text-muted mt-1">Final sale: not returnable</p>}
                <CartLineControls variantId={v.id} quantity={item.quantity} max={v.stock} />
              </div>
            </li>
          ))}
        </ul>
      </div>
      <aside className="bg-mist p-6 h-fit lg:sticky lg:top-24">
        <h2 className="font-semibold uppercase tracking-wide text-sm">Order summary</h2>
        <dl className="mt-5 space-y-2 text-sm">
          <div className="flex justify-between"><dt>Subtotal</dt><dd>{formatPrice(subtotal)}</dd></div>
          <div className="flex justify-between"><dt>Standard delivery</dt><dd>{toFree <= 0 ? "Free" : formatPrice(SHIPPING.standard.fee)}</dd></div>
        </dl>
        {toFree > 0 && <p className="text-xs text-muted mt-3">Add {formatPrice(toFree)} more for free standard delivery.</p>}
        <div className="flex justify-between font-semibold mt-5 pt-4 border-t border-line">
          <span>Estimated total</span><span>{formatPrice(subtotal + (toFree <= 0 ? 0 : SHIPPING.standard.fee))}</span>
        </div>
        <form action={startCheckout}><button className="btn w-full mt-6">Checkout</button></form>
        <p className="text-xs text-muted mt-3 text-center">Cash on delivery · Express and same-day options at checkout</p>
      </aside>
    </div>
  );
}
