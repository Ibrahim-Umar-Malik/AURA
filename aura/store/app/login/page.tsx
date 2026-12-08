import AuthForm from "@/components/AuthForm";

export const metadata = { title: "Sign in" };

export default async function LoginPage(props: PageProps<"/login">) {
  const { next } = await props.searchParams;
  return (
    <div className="mx-auto max-w-md px-4 py-16">
      <h1 className="font-display text-4xl font-extrabold">Sign in</h1>
      <p className="text-muted mt-2 text-sm">Track orders, start returns and let AURA look up your orders in chat.</p>
      <AuthForm mode="login" next={typeof next === "string" ? next : undefined} />
    </div>
  );
}
