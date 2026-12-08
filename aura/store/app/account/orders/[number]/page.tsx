import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import OrderView from "@/components/OrderView";
import { currentCustomer } from "@/lib/session";
import { orderDetail } from "@/lib/store";

export const metadata = { title: "Order details" };

export default async function MyOrderPage(props: PageProps<"/account/orders/[number]">) {
  const customer = await currentCustomer();
  if (!customer) redirect("/login");
  const detail = await orderDetail(decodeURIComponent((await props.params).number));
  if (!detail || detail.order.customerId !== customer.id) notFound();
  return (
    <div className="mx-auto max-w-4xl px-4 py-10">
      <Link href="/account" className="text-sm underline">← My orders</Link>
      <div className="mt-6"><OrderView detail={detail} owner /></div>
    </div>
  );
}
