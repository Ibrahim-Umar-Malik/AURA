import { redirect } from "next/navigation";

// Customer portal uses session-based access — no separate signup needed
export default function UserSignup() {
  redirect("/user/login");
}
