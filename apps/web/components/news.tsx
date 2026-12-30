import type { components } from "../lib/api-types";
import { Failed } from "./failed";
import { Time } from "./time";

type Data = components["schemas"]["NewsPage"];

const FAILED: Record<NonNullable<NonNullable<Data["reading"]>["problem"]>, string> = {
  unreachable: "The news source could not be reached. Try again later.",
  refused: "The news source refused the request. Wait a while before trying again.",
  unknown_ticker:
    "The news source does not know this ticker. If the ticker is wrong, correct it in your company list, then run make start.",
  odd: "The news source's answer could not be used, so nothing of it was kept.",
};

/** What was written lately about the company. Every headline is outside text, shown as text. */
export function News({ news }: { news: Data }) {
  const { reading, stories, days } = news;
  return (
    <section aria-label="News" className="border-t border-line">
      <h2 className="px-4 pt-5 pb-2 text-sm font-semibold sm:px-6">
        News
        <span className="ml-3 font-normal text-dim">
          {reading?.read_at ? (
            <>
              From {reading.source}, read <Time at={reading.read_at} />
            </>
          ) : (
            "Not read yet"
          )}
        </span>
      </h2>
      {reading?.problem && (
        <Failed what="news refresh" reading={reading}>
          {FAILED[reading.problem]}
        </Failed>
      )}
      {stories.length > 0 ? (
        <>
          <p className="max-w-[80ch] px-4 pb-3 text-xs text-dim sm:px-6">
            {reading?.source} chooses the stories for this ticker. Some only mention the
            company, and some can be about another one with a similar name or ticker: for
            a few companies, most of them.
          </p>
          <ul className="max-w-[80ch] space-y-3 px-4 pt-1 pb-5 text-sm wrap-anywhere sm:px-6">
            {stories.map((story) => (
              <li key={story.url}>
                <a
                  href={story.url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline decoration-faint underline-offset-4 hover:decoration-accent"
                >
                  {/* Whatever direction its language has, it stays inside the link. */}
                  <bdi>{story.headline}</bdi>
                </a>
                <span className="block text-xs text-dim">
                  <bdi>{story.publisher}</bdi>, <Time at={story.published_at} />
                </span>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="px-4 pt-1 pb-5 text-sm text-dim sm:px-6">
          {reading?.read_at
            ? `No recent news found: nothing we have is from the last ${days} days.`
            : reading?.problem
              ? "No news was read yet."
              : "Refresh reads the news, which takes a few seconds."}
        </p>
      )}
    </section>
  );
}
