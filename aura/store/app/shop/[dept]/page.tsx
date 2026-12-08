import { notFound } from "next/navigation";
import Listing from "@/components/Listing";
import { DEPARTMENTS } from "@/lib/store";

const SPECIAL = {
  sale: { title: "Sale", subtitle: "Up to 30% off selected styles while stocks last.", preset: { sale: true } },
  new: { title: "New in", subtitle: "The latest drops across every department.", preset: { isNew: true } },
} as const;

export async function generateMetadata(props: PageProps<"/shop/[dept]">) {
  const { dept } = await props.params;
  const d = DEPARTMENTS.find((x) => x.slug === dept);
  return { title: d?.name ?? SPECIAL[dept as keyof typeof SPECIAL]?.title ?? "Shop" };
}

export default async function DepartmentPage(props: PageProps<"/shop/[dept]">) {
  const { dept } = await props.params;
  const params = await props.searchParams;
  const special = SPECIAL[dept as keyof typeof SPECIAL];
  if (special) {
    return <Listing title={special.title} subtitle={special.subtitle} base={`/shop/${dept}`} params={params} preset={special.preset} />;
  }
  const d = DEPARTMENTS.find((x) => x.slug === dept);
  if (!d) notFound();
  return <Listing title={d.name} base={`/shop/${dept}`} department={d.slug} params={params} />;
}
