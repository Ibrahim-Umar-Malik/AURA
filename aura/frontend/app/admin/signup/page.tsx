import { redirect } from "next/navigation";

// Accounts are created by a signed-in admin under Settings > Team members.
export default function AdminSignup() {
  redirect("/admin/settings");
}
