import { defineConfig } from "vitest/config";

// Unit tests are *.test.*, browser tests are *.spec.* (playwright.config.ts). Both look in the
// whole app, so a test in either name always runs, wherever it is.
export default defineConfig({
  test: {
    include: ["**/*.test.?(c|m)[jt]s?(x)"],
    setupFiles: ["./test/no-network.ts"],
    allowOnly: false,
  },
});
