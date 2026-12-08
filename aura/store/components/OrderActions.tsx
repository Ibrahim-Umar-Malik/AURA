"use client";
import { useActionState, useState, useTransition } from "react";
import { cancelMyOrder, returnItem, type FormState } from "@/app/actions";
import { RETURN_REASONS } from "@/lib/policy";

export default function OrderActions(props: { kind: "cancel"; orderNumber: string } | { kind: "return"; orderNumber: string; itemId: number }) {
  if (props.kind === "cancel") return <Cancel orderNumber={props.orderNumber} />;
  return <Return orderNumber={props.orderNumber} itemId={props.itemId} />;
}

function Cancel({ orderNumber }: { orderNumber: string }) {
  const [pending, start] = useTransition();
  const [state, setState] = useState<FormState>();
  return (
    <div className="border border-line p-4 flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm">You can cancel within 2 hours while the order is Pending or Confirmed.</p>
      <button className="btn btn-outline !h-10" disabled={pending}
        onClick={() => { if (confirm("Cancel this order?")) start(async () => setState(await cancelMyOrder(orderNumber))); }}>
        {pending ? "Cancelling…" : "Cancel order"}
      </button>
      {state?.error && <p className="w-full text-sm text-sale">{state.error}</p>}
    </div>
  );
}

function Return({ orderNumber, itemId }: { orderNumber: string; itemId: number }) {
  const [open, setOpen] = useState(false);
  const [state, action, pending] = useActionState(returnItem, undefined);
  if (state?.ok) return <p className="text-xs text-green-700 mt-2 max-w-xs">{state.ok}</p>;
  if (!open) return <button onClick={() => setOpen(true)} className="text-xs underline underline-offset-2 mt-2">Return this item</button>;
  return (
    <form action={action} className="mt-3 text-left space-y-2 bg-mist p-3 w-72">
      <input type="hidden" name="orderNumber" value={orderNumber} />
      <input type="hidden" name="itemId" value={itemId} />
      <label className="label" htmlFor={`r${itemId}`}>Reason</label>
      <select id={`r${itemId}`} name="reason" className="field !h-10 text-sm" required defaultValue="">
        <option value="" disabled>Choose a reason</option>
        {RETURN_REASONS.map((r) => <option key={r}>{r}</option>)}
      </select>
      <textarea name="details" rows={2} placeholder="Anything we should know? (optional)" className="field text-sm" />
      <div className="flex gap-4 text-sm">
        <label className="flex items-center gap-1.5"><input type="radio" name="method" value="pickup" defaultChecked /> Home pickup</label>
        <label className="flex items-center gap-1.5"><input type="radio" name="method" value="dropoff" /> Drop-off</label>
      </div>
      {state?.error && <p className="text-xs text-sale">{state.error}</p>}
      <div className="flex gap-2">
        <button className="btn !h-9 !text-xs flex-1" disabled={pending}>{pending ? "Sending…" : "Request return"}</button>
        <button type="button" onClick={() => setOpen(false)} className="btn btn-outline !h-9 !text-xs">Cancel</button>
      </div>
    </form>
  );
}
