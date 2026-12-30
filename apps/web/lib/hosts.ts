// The names this app may be opened under. A web page the owner visits could point its own
// name at this computer; such a request is refused (ADR-005).
const ALLOWED = new Set(["localhost", "127.0.0.1"]);

export function isOwnHost(header: string | null): boolean {
  return ALLOWED.has((header ?? "").replace(/:\d+$/, "").toLowerCase());
}
