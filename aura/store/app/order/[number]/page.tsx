import Link from "next/link";
import { notFound } from "next/navigation";
import OrderView from "@/components/OrderView";
import { currentCustomer } from "@/lib/session";
import { canView, orderDetail } from "@/lib/store";

export const metadata = { title: "Order" };

export default async function OrderPage(props: PageProps<"/order/[number]">) {
  const { number } = await props.params;
  const { placed } = await props.searchParams;
  const detail = await orderDetail(decodeURIComponent(number));
  if (!detail || !(await canView(detail.order))) notFound();
  const customer = await currentCustomer();
  const owner = !!customer && detail.order.customerId === customer.id;
  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      {placed && (
        <div className="bg-mist p-6 mb-10">
          <p className="font-display text-2xl font-extrabold">Thank you, your order is placed.</p>
          <p className="text-sm text-muted mt-2">
            We&apos;ve saved your order {detail.order.orderNumber}. Pay in cash when it arrives. Questions? Ask AURA in the chat
            {owner ? " — it can see this order for you." : "; sign in with the same email to let AURA look up your orders."}
          </p>
        </div>
      )}
      <OrderView detail={detail} owner={owner} />
      {owner && <Link href="/account" className="inline-block mt-10 text-sm underline">Back to my orders</Link>}
    </div>
  );
}
