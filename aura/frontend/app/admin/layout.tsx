"use client";
import { useEffect } from "react";
import { useRouter, usePathname } from "next/navigation";
import Sidebar from "@/components/admin/Sidebar";
import AdminHeader from "@/components/admin/AdminHeader";
import { isLoggedIn } from "@/lib/auth";
import { LiveAdminProvider } from "@/lib/liveAdmin";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    const publicPaths = ["/admin/login", "/admin/signup"];
    if (!publicPaths.includes(pathname) && !isLoggedIn()) {
      router.replace("/admin/login");
    }
  }, [pathname, router]);

  const isPublic = pathname === "/admin/login" || pathname === "/admin/signup";

  if (isPublic) {
    return <div className="h-full">{children}</div>;
  }

  return (
    <LiveAdminProvider>
      <div className="h-full flex">
        <Sidebar />
        <div className="flex-1 flex flex-col overflow-hidden">
          <AdminHeader />
          <main className="flex-1 overflow-y-auto bg-gray-50 p-6">
            {children}
          </main>
        </div>
      </div>
    </LiveAdminProvider>
  );
}
