import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import { isOwnHost } from "./lib/hosts";

// No `matcher`, so that it runs for every address, scripts and styles included.
export function proxy(request: NextRequest) {
  if (isOwnHost(request.headers.get("host"))) return NextResponse.next();
  return new NextResponse("This address is not one of this app's own.\n", {
    status: 400,
  });
}
