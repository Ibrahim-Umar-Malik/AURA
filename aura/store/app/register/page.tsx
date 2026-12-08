import AuthForm from "@/components/AuthForm";

export const metadata = { title: "Create account" };

export default async function RegisterPage(props: PageProps<"/register">) {
  const { next } = await props.searchParams;
  return (
    <div className="mx-auto max-w-md px-4 py-16">
      <h1 className="font-display text-4xl font-extrabold">Create account</h1>
      <p className="text-muted mt-2 text-sm">One account for orders, returns and chat support.</p>
      <AuthForm mode="register" next={typeof next === "string" ? next : undefined} />
    </div>
  );
}
