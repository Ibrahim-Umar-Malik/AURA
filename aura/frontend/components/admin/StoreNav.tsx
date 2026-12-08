"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { RealOnlyToggle } from "@/lib/realOnly";

const TABS = [
  ["/admin/store", "Overview"], ["/admin/store/orders", "Orders"], ["/admin/store/returns", "Returns"],
  ["/admin/store/carts", "Abandoned carts"],
] as const;

export default function StoreNav({ title, subtitle, right }: { title: string; subtitle?: string; right?: React.ReactNode }) {
  const path = usePathname();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-orange-500">AURA Wear store</p>
          <h1 className="text-2xl font-bold text-gray-900">{title}</h1>
          {subtitle && <p className="text-sm text-gray-500 mt-0.5">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">{right}<RealOnlyToggle /></div>
      </div>
      <nav className="flex gap-1 border-b border-gray-200">
        {TABS.map(([href, label]) => {
          const active = href === "/admin/store" ? path === href : path.startsWith(href);
          return (
            <Link key={href} href={href}
              className={`px-4 py-2 text-sm -mb-px border-b-2 ${active ? "border-orange-500 text-orange-600 font-semibold" : "border-transparent text-gray-500 hover:text-gray-800"}`}>
              {label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
