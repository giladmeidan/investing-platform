import { expect, test } from "vitest";
import { isOwnHost } from "../lib/hosts";

test.each(["localhost", "localhost:3100", "127.0.0.1:3100", "LOCALHOST"])(
  "%s is this app",
  (host) => expect(isOwnHost(host)).toBe(true),
);

test.each([null, "", "evil.example", "localhost.evil.example:3100", "evil.example:3100"])(
  "%s is refused",
  (host) => expect(isOwnHost(host)).toBe(false),
);
