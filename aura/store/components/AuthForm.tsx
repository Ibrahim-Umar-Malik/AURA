"use client";
import Link from "next/link";
import { useActionState } from "react";
import { login, register } from "@/app/actions";

export default function AuthForm({ mode, next }: { mode: "login" | "register"; next?: string }) {
  const [state, action, pending] = useActionState(mode === "login" ? login : register, undefined);
  return (
    <form action={action} className="mt-8 space-y-4">
      <input type="hidden" name="next" value={next ?? ""} />
      {mode === "register" && (
        <div><label className="label" htmlFor="name">Full name</label><input id="name" name="name" required className="field" autoComplete="name" /></div>
      )}
      <div><label className="label" htmlFor="email">Email</label><input id="email" name="email" type="email" required className="field" autoComplete="email" /></div>
      <div>
        <label className="label" htmlFor="password">Password</label>
        <input id="password" name="password" type="password" required minLength={mode === "register" ? 8 : undefined} className="field"
          autoComplete={mode === "login" ? "current-password" : "new-password"} />
      </div>
      {state?.error && <p className="text-sm text-sale" role="alert">{state.error}</p>}
      <button className="btn w-full" disabled={pending}>{pending ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
      <p className="text-sm text-center text-muted">
        {mode === "login"
          ? <>New to AURA Wear? <Link href={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="underline text-ink">Create an account</Link></>
          : <>Already have an account? <Link href={`/login${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="underline text-ink">Sign in</Link></>}
      </p>
    </form>
  );
}
