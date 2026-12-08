import { NextResponse, type NextRequest } from "next/server";

/** Gives every visitor an anonymous id (cookie aw_vid) for funnel analytics; protects /account. */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (pathname.startsWith("/account") && !request.cookies.get("aw_session")) {
    const login = new URL("/login", request.url);
    login.searchParams.set("next", pathname);
    return NextResponse.redirect(login);
  }
  const response = NextResponse.next();
  if (!request.cookies.get("aw_vid")) {
    response.cookies.set("aw_vid", crypto.randomUUID(), {
      httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 365,
    });
  }
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/).*)"],
};
