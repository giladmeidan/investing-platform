import {
  cameOf,
  others,
  type ScoutPage,
  type SeenCompany,
  type ShownLook,
} from "../lib/scout";
import { callCost, dollars } from "../lib/spending";
import Link from "next/link";
import { LINK, Outcome } from "./ideas";
import { Time } from "./time";

const PAD = "px-4 sm:px-6";

/** What the floor looked at by itself, what it chose and why, and what it passed over. */
export function Scout({ scout, automatic }: { scout: ScoutPage; automatic: boolean }) {
  const { looks, a_week: most, this_week: chosen } = scout;
  return (
    <section
      id="search"
      aria-label="Ideas the floor looks for"
      className="border-b border-line pt-5 text-sm"
    >
      <div className={`space-y-2 pb-3 ${PAD}`}>
        <h2 className="font-semibold">Ideas the floor looks for</h2>
        {scout.on ? (
          <>
            <p>
              {chosen} of {most} chosen this week.
              {!automatic &&
                " Automatic runs are off, so it does not look by itself now."}
            </p>
            {scout.stopped && <Stopped scout={scout} />}
            <p className="max-w-[80ch] text-xs text-dim">
              In the first daily run from Saturday on, code lists what is new at each
              company: reports, announcements, and prices that moved more than usual. If
              anything is, an AI chooses at most {most} to work out, or none. After
              results or another large announcement it may look on other days too, for the
              same {most} a week. Ideas that you ask for do not count.
            </p>
          </>
        ) : (
          <p>It is turned off in the settings.</p>
        )}
      </div>
      {looks.length === 0 ? (
        <p className={`pb-5 text-dim ${PAD}`}>It has not looked yet.</p>
      ) : (
        looks.map((look, at) => <Look key={look.id} look={look} open={at === 0} />)
      )}
    </section>
  );
}

function Stopped({ scout }: { scout: ScoutPage }) {
  return (
    <p role="status" className="max-w-[80ch]">
      <strong className="font-semibold text-accent">
        The search has stopped for this month.
      </strong>{" "}
      It ends at {dollars(scout.limit)}. {dollars(scout.spent)} is spent on running, and
      one more idea may cost up to {dollars(scout.one_idea)}. Company files, Ask and ideas
      that you ask for go on, up to the month&apos;s own limit. The search begins again
      next month.
    </p>
  );
}

function Look({ look, open }: { look: ShownLook; open: boolean }) {
  const { companies } = look;
  const of = (state: SeenCompany["state"]) =>
    companies.filter((one) => one.state === state);
  const chosen = of("chosen");
  const passed = of("passed_over");
  // An open idea is named below in one line, unless there is more to say.
  const notNow = [
    ...of("open_idea").filter((one) => one.why),
    ...of("not_now"),
    ...of("limited"),
  ];
  const rest = others(companies);
  return (
    <details open={open} className="border-t border-line">
      <summary className={`cursor-pointer py-2 hover:bg-raised ${PAD}`}>
        {look.kind === "weekly" ? "Weekly look" : "Look after large news"},{" "}
        <Time at={look.made_at} />
        <span className="ml-3 font-mono text-xs text-dim">{callCost(look.cost)}</span>
        <span className="block pl-4 text-xs">{cameOf(look)}</span>
      </summary>
      <div className={`space-y-4 pt-1 pb-5 ${PAD}`}>
        {chosen.length > 0 && (
          <ol className="space-y-4">
            {chosen.map((one) => (
              <Chosen key={one.ticker} company={one} />
            ))}
          </ol>
        )}
        {passed.length > 0 && (
          <div>
            <h3 className="font-semibold">Passed over</h3>
            <ul>
              {passed.map((one) => (
                <li key={one.ticker}>
                  <details>
                    <summary className="cursor-pointer py-0.5 hover:text-accent">
                      <Name company={one} />
                    </summary>
                    <Facts facts={one.facts} />
                  </details>
                </li>
              ))}
            </ul>
          </div>
        )}
        {notNow.length > 0 && (
          <div>
            <h3 className="font-semibold">Not possible now</h3>
            <ul>
              {notNow.map((one) => (
                <li key={one.ticker} className="max-w-[80ch] py-0.5">
                  <Name company={one} />: <span className="text-dim">{one.why}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {rest && <p className="max-w-[80ch] text-dim">{rest}</p>}
        <p className="max-w-[80ch] text-xs text-dim">
          New since <Time at={look.since} />. News of a company that had to wait can be
          older.
          {look.scout && ` Chosen by ${look.scout}, ${look.answered_by}.`}
          {look.refused > 0 &&
            ` Code threw away ${look.refused === 1 ? "1 choice" : `${look.refused} choices`}: too many, or resting on facts that are not in the list.`}
        </p>
      </div>
    </details>
  );
}

function Name({ company }: { company: SeenCompany }) {
  return (
    <>
      <span className="font-mono font-medium text-accent">{company.ticker}</span>{" "}
      <bdi>{company.name}</bdi>
    </>
  );
}

function Chosen({ company }: { company: SeenCompany }) {
  const { why, idea, said, facts } = company;
  const rest = facts.filter((one) => !one.named);
  return (
    <li>
      <h3 className="flex flex-wrap items-baseline gap-x-3">
        <span>
          <Name company={company} />
        </span>
        {idea && <Outcome outcome={idea.outcome} />}
      </h3>
      <p className="max-w-[80ch] text-base">
        {why ? (
          <bdi>{why}</bdi>
        ) : (
          <span className="text-sm text-dim">
            Its reason in words did not stand the check. It rests on:
          </span>
        )}
      </p>
      <Facts facts={facts.filter((one) => one.named)} />
      <p className="mt-1">
        {idea ? (
          <Link href={`/ideas/${idea.id}`} className={LINK}>
            Open what came of it
          </Link>
        ) : (
          <span className="text-dim">{said}</span>
        )}
      </p>
      {rest.length > 0 && (
        <details className="text-xs">
          <summary className="cursor-pointer py-1 text-dim hover:text-accent">
            What else was in its list
          </summary>
          <Facts facts={rest} />
        </details>
      )}
    </li>
  );
}

function Facts({ facts }: { facts: SeenCompany["facts"] }) {
  return (
    <ul className="max-w-[80ch] list-disc space-y-0.5 pl-5 text-sm marker:text-dim">
      {facts.map((fact, at) => (
        <li key={at} className={fact.new ? undefined : "text-dim"}>
          <bdi className="wrap-anywhere">{fact.text}</bdi>
          {fact.url && (
            <>
              {" "}
              <a href={fact.url} target="_blank" rel="noreferrer" className={LINK}>
                Open it at the SEC
              </a>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}
