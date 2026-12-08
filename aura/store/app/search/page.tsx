import Listing from "@/components/Listing";
import { track } from "@/lib/store";

export const metadata = { title: "Search" };

export default async function SearchPage(props: PageProps<"/search">) {
  const params = await props.searchParams;
  const q = (Array.isArray(params.q) ? params.q[0] : params.q)?.trim() ?? "";
  if (q) await track("search", { data: { q } });
  return (
    <Listing title={q ? `“${q}”` : "Search"} subtitle={q ? "Search results" : "Type in the search box to find products."}
      base="/search" params={params} empty={!q} />
  );
}
