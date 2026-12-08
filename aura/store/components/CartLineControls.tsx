"use client";
import { useTransition } from "react";
import { updateCartLine } from "@/app/actions";

export default function CartLineControls({ variantId, quantity, max }: { variantId: number; quantity: number; max: number }) {
  const [pending, start] = useTransition();
  const set = (q: number) => start(() => updateCartLine(variantId, q));
  return (
    <div className={`flex items-center gap-4 mt-3 ${pending ? "opacity-50" : ""}`}>
      <div className="flex items-center border border-line">
        <button onClick={() => set(quantity - 1)} disabled={pending} className="w-9 h-9" aria-label="Decrease quantity">−</button>
        <span className="w-8 text-center text-sm" aria-live="polite">{quantity}</span>
        <button onClick={() => set(quantity + 1)} disabled={pending || quantity >= max} className="w-9 h-9 disabled:opacity-30" aria-label="Increase quantity">+</button>
      </div>
      <button onClick={() => set(0)} disabled={pending} className="text-xs underline underline-offset-2 text-muted hover:text-ink">Remove</button>
    </div>
  );
}
