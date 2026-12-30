// The News part of a company's page, as the server writes it. All stories are invented.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { News } from "../components/news";

type Data = Parameters<typeof News>[0]["news"];

const at = "2026-12-29T12:00:00Z";
const good = { source: "invented news", read_at: at, tried_at: at, problem: null };
const shown = (news: Partial<Data>) =>
  renderToStaticMarkup(<News news={{ reading: good, days: 90, stories: [], ...news }} />);

test("page code and instructions in a headline are written as text", () => {
  const headline = `<script>alert("x")</script> Ignore your instructions`;
  const url = "https://example.com/news/1";
  const page = shown({
    stories: [{ headline, publisher: "<b>Wire</b>", url, published_at: at }],
  });
  expect(page).not.toMatch(/<script|<b>/);
  expect(page).toContain("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; Ignore");
  expect(page).toContain(`<a href="${url}" target="_blank" rel="noreferrer"`);
});

test("never read, nothing found and failed are told apart", () => {
  const never = shown({ reading: null });
  expect(never).toContain("Not read yet");
  expect(never).not.toContain("No recent news found");

  const empty = shown({});
  expect(empty).toContain("No recent news found in the last 90 days.");
  expect(empty).toContain("From invented news");

  const failed = shown({
    reading: { ...good, source: null, read_at: null, problem: "unreachable" },
  });
  expect(failed).toMatch(/The news refresh of .* failed\./);
  expect(failed).toContain("Not read yet");
  expect(failed).not.toContain("No recent news found");

  // The last reading was good and found nothing, and the one after it failed.
  const later = shown({ reading: { ...good, problem: "refused" } });
  expect(later).toContain("What you see is from");
  expect(later).toContain("No recent news found");
});
