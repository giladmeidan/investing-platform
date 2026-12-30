/** How often the browser asks whether everything is working, and retries a failed screen. */
export const statusEveryMs = () => Number(process.env.STATUS_EVERY_MS ?? 5000);
