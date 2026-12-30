// Every web test: no network. This computer stays reachable. The Python twin is /conftest.py.
import net from "node:net";

const LOCAL = new Set(["localhost", "127.0.0.1", "::1"]);
const realConnect = net.Socket.prototype.connect;

function hostOf(args: unknown[]): string {
  const first = Array.isArray(args[0]) ? (args[0] as unknown[])[0] : args[0];
  if (typeof first === "object" && first !== null) {
    const { host, path } = first as { host?: string; path?: string };
    return path ? "localhost" : (host ?? "localhost");
  }
  if (typeof first === "string" && Number.isNaN(Number(first))) return "localhost"; // a socket file
  return typeof args[1] === "string" ? args[1] : "localhost";
}

net.Socket.prototype.connect = function (this: net.Socket, ...args: unknown[]) {
  const host = hostOf(args);
  if (!LOCAL.has(host)) {
    // Later, as a real failure would come: the caller first finishes setting up the socket.
    const error = new Error(`tests must not use the network (tried ${host}); use a fake`);
    process.nextTick(() => this.destroy(error));
    return this;
  }
  return Reflect.apply(realConnect, this, args) as net.Socket;
} as typeof realConnect;
