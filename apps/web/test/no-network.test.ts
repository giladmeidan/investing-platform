import net from "node:net";
import type { AddressInfo } from "node:net";
import { expect, test } from "vitest";

test("fetch to an outside address is refused", async () => {
  const error: unknown = await fetch("https://example.com").catch((e: unknown) => e);
  expect(String((error as Error).cause)).toContain("must not use the network");
});

test("this computer stays reachable", async () => {
  const server = net.createServer((socket) => socket.end("hello"));
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  const { port } = server.address() as AddressInfo;
  const text = await new Promise<string>((done, fail) => {
    net
      .connect(port, "127.0.0.1")
      .on("data", (data) => done(data.toString()))
      .on("error", fail);
  });
  server.close();
  expect(text).toBe("hello");
});
