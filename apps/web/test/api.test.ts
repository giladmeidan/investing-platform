import http from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { read } from "../lib/api";

let server: http.Server;
let reply: (response: http.ServerResponse) => void;

beforeEach(async () => {
  server = http.createServer((_, response) => reply(response));
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  vi.stubEnv("API_URL", `http://127.0.0.1:${(server.address() as AddressInfo).port}`);
  vi.stubEnv("API_TIMEOUT_MS", "200");
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  server.closeAllConnections();
  server.close();
});

const failed = (problem: string) => ({ ok: false, problem });

test("an answer is passed on", async () => {
  reply = (response) => response.end('{"status":"ok"}');
  expect(await read("/health")).toEqual({ ok: true, data: { status: "ok" } });
});

test("a missing database is told apart from other errors", async () => {
  reply = (response) => {
    response.statusCode = 503;
    response.end(
      '{"error":{"code":"database_unavailable","message":"","request_id":"1"}}',
    );
  };
  expect(await read("/companies")).toEqual(failed("database"));
  reply = (response) => {
    response.statusCode = 500;
    response.end('{"error":{"code":"unexpected","message":"","request_id":"1"}}');
  };
  expect(await read("/companies")).toEqual(failed("api"));
});

test("an API that says nothing, or something odd, is a problem and never a crash", async () => {
  reply = () => undefined;
  expect(await read("/companies")).toEqual(failed("api"));
  reply = (response) => response.end("<html>");
  expect(await read("/companies")).toEqual(failed("api"));
});

test("an API that is not there is a problem", async () => {
  vi.stubEnv("API_URL", "http://127.0.0.1:1");
  expect(await read("/companies")).toEqual(failed("api"));
});
