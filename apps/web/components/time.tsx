export function Time({ at }: { at: string }) {
  const text = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(new Date(at));
  return <time dateTime={at}>{text} UTC</time>;
}
