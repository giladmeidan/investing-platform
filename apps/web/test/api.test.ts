import http from "node:http";
import type { AddressInfo } from "node:net";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { read, readCompany, refreshCompany } from "../lib/api";

let server: http.Server;
let reply: (response: http.ServerResponse, request: http.IncomingMessage) => void;

beforeEach(async () => {
  server = http.createServer((request, response) => reply(response, request));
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

test("a company that is not on the list is told apart", async () => {
  reply = (response) => {
    response.statusCode = 404;
    response.end('{"error":{"code":"not_found","message":"","request_id":"1"}}');
  };
  expect(await readCompany("NONE")).toEqual(failed("not_found"));
});

test("a refresh may take longer than reading, and its ticker stays in its place", async () => {
  vi.stubEnv("REFRESH_TIMEOUT_MS", "2000");
  const asked: string[] = [];
  reply = (response, request) => {
    asked.push(`${request.method} ${request.url}`);
    setTimeout(() => response.end('{"problem":null}'), 400);
  };
  expect(await refreshCompany("A/../B", true)).toBe(true);
  expect(asked.sort()).toEqual([
    "POST /companies/A%2F..%2FB/announcements/refresh",
    "POST /companies/A%2F..%2FB/news/refresh",
    "POST /companies/A%2F..%2FB/prices/refresh",
    "POST /companies/A%2F..%2FB/refresh",
    "POST /companies/A%2F..%2FB/texts/refresh",
    "POST /dollar/refresh",
  ]);
});

test("one source that never answers does not stop the others", async () => {
  vi.stubEnv("REFRESH_TIMEOUT_MS", "200");
  const answered: string[] = [];
  reply = (response, request) => {
    if (request.url === "/companies/A/refresh") return;
    answered.push(request.url ?? "");
    response.end('{"problem":null}');
  };
  expect(await refreshCompany("A", true)).toBe(false);
  expect(answered.sort()).toEqual([
    "/companies/A/announcements/refresh",
    "/companies/A/news/refresh",
    "/companies/A/prices/refresh",
    "/companies/A/texts/refresh",
    "/dollar/refresh",
  ]);
  expect(await refreshCompany("A", false)).toBe(true);
});

test("after the SEC refused, it is not asked for anything more", async () => {
  const asked: string[] = [];
  let refusing = "/companies/A/refresh";
  reply = (response, request) => {
    asked.push(request.url ?? "");
    const refused = request.url === refusing;
    response.end(JSON.stringify({ problem: refused ? "refused" : null }));
  };
  expect(await refreshCompany("A", true)).toBe(true);
  expect(asked).not.toContain("/companies/A/texts/refresh");
  refusing = "/companies/A/texts/refresh";
  expect(await refreshCompany("A", true)).toBe(true);
  expect(asked).toContain("/companies/A/texts/refresh");
  expect(asked).not.toContain("/companies/A/announcements/refresh");
});
