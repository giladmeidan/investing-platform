import { revalidatePath } from "next/cache";
import { notFound, redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Announcements } from "../../../components/announcements";
import { FilePanel } from "../../../components/company-file";
import { FiguresChart } from "../../../components/figures-chart";
import { IdeasPanel } from "../../../components/ideas";
import { News } from "../../../components/news";
import { Prices } from "../../../components/prices";
import { RefreshButton } from "../../../components/refresh";
import { Reports } from "../../../components/reports";
import { Retry } from "../../../components/retry";
import { Reading, Screen } from "../../../components/screen";
import { Time } from "../../../components/time";
import { Valuation } from "../../../components/valuation";
import {
  type Currency,
  readAnnouncements,
  readCompany,
  readFile,
  readIdeaPanel,
  readNews,
  readPrices,
  readTexts,
  readValuation,
  refreshCompany,
  type Span,
} from "../../../lib/api";
import type { components } from "../../../lib/api-types";
import {
  day,
  digitsFor,
  inFull,
  inMillions,
  partName,
  MEASURES,
  percent,
  type Period,
  type Ratio,
  type ReportLink,
  type Value,
} from "../../../lib/figures";
import { choiceOf } from "../../../lib/prices";
import { statusEveryMs } from "../../../lib/settings";

type Company = components["schemas"]["CompanyPage"];
type LastReading = components["schemas"]["LastReading"];
type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const tickerOf = async ({ params }: Props) => decodeURIComponent((await params).ticker);

export async function generateMetadata(props: Props) {
  return { title: await tickerOf(props) };
}

export default async function Page(props: Props) {
  const ticker = await tickerOf(props);
  const asked = await props.searchParams;
  const { span, currency } = choiceOf(asked);
  const [company, prices, valuation, news, texts, file, announcements, idea] =
    await Promise.all([
      readCompany(ticker),
      readPrices(ticker, span, currency),
      readValuation(ticker),
      readNews(ticker),
      readTexts(ticker),
      readFile(ticker),
      readAnnouncements(ticker),
      readIdeaPanel(ticker),
    ]);
  if (!company.ok) {
    if (company.problem === "not_found") notFound();
    return (
      <Screen title={ticker}>
        <Reading>
          <p>
            {company.problem === "database"
              ? "This company cannot be read, because the database is not answering."
              : "This company cannot be read, because the app's API is not answering."}{" "}
            It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  const { data } = company;
  const linkTo = (span: Span, currency?: Currency) =>
    `/companies/${encodeURIComponent(ticker)}?${new URLSearchParams({ span, ...(currency && { currency }) })}`;
  // What the action needs goes to the browser and back, so it can only be plain values.
  const [here, hasReports] = [linkTo(span, currency), data.reports !== "none"];
  async function refresh() {
    "use server";
    const finished = await refreshCompany(ticker, hasReports);
    revalidatePath("/companies", "layout");
    // The page itself says how the readings went. This is for when the API never said.
    redirect(`${here}${finished ? "" : "&refresh=failed"}`);
  }
  return (
    <Screen title={data.name} fact={data.ticker}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-4 py-2.5 text-sm sm:px-6">
        <form action={refresh}>
          <RefreshButton />
        </form>
        <p className="text-dim">
          {data.reports === "none"
            ? "Reads the prices and the news"
            : "Reads the prices, the news and the company's reports and announcements. New ones can take a minute"}
        </p>
      </div>
      {asked.refresh === "failed" && (
        <p
          role="status"
          className="border-b border-bad/40 bg-bad/10 px-4 py-2 text-sm sm:px-6"
        >
          <strong className="font-semibold text-bad">The refresh did not finish.</strong>{" "}
          What you see is what was stored before.
        </p>
      )}
      {file.ok ? (
        <FilePanel page={file.data} />
      ) : (
        <Note>The company&apos;s file cannot be read right now.</Note>
      )}
      {idea.ok ? (
        <IdeasPanel page={idea.data} failed={asked.look === "failed"} />
      ) : (
        <Note>The ideas on this company cannot be read right now.</Note>
      )}
      {prices.ok ? (
        <Prices prices={prices.data} span={span} linkTo={linkTo} />
      ) : (
        <Note>The prices cannot be read right now. Open the page again in a moment.</Note>
      )}
      {data.reports === "none" ? (
        <Reading>
          <p>
            <strong className="font-semibold">Limited.</strong> {data.name} files no
            reports with the SEC, the only free source of company figures this app reads.
            So there are no sales, profits or cash flows here, and no announcements: those
            stand at the Tel Aviv exchange, which this app does not read.
          </p>
        </Reading>
      ) : (
        <>
          {valuation.ok ? (
            <Valuation valuation={valuation.data} />
          ) : (
            <Note>
              The price against the profit cannot be shown right now. Open the page again
              in a moment.
            </Note>
          )}
          {texts.ok ? (
            <Reports ticker={ticker} texts={texts.data} />
          ) : (
            <Note>
              The text of the reports cannot be read right now. Open the page again in a
              moment.
            </Note>
          )}
          {announcements.ok ? (
            <Announcements ticker={ticker} list={announcements.data} />
          ) : (
            <Note>
              The announcements cannot be read right now. Open the page again in a moment.
            </Note>
          )}
          <Figures company={data} />
        </>
      )}
      {news.ok ? (
        <News news={news.data} />
      ) : (
        <Note>The news cannot be read right now. Open the page again in a moment.</Note>
      )}
    </Screen>
  );
}

function Figures({ company }: { company: Company }) {
  const { reading, years, quarters, latest_reports: latest } = company;
  return (
    <>
      <div className="px-4 pt-5 pb-2 text-sm sm:px-6">
        <h2 className="inline font-semibold">Figures from the reports</h2>
        <p className="ml-3 inline text-dim">
          {reading?.read_at ? (
            <>
              Updated <Time at={reading.read_at} />
              {reading.company_name && (
                <> from the SEC&apos;s data on {reading.company_name}</>
              )}
            </>
          ) : (
            "Not read yet"
          )}
        </p>
      </div>
      {reading?.problem && <Failed reading={reading} />}
      {years.length > 0 ? (
        <>
          <Late reports={company.without_figures} />
          <YearChart years={years} />
          <Table title="Financial years" periods={years}>
            &quot;Not found&quot; means that the company gave no such figure under a name
            this app knows. &quot;Not comparable&quot; means that later reports restated
            only one of the two figures. A figure marked &quot;calculated&quot; is not in
            the reports itself: below it are the two that it comes from, each with its
            report.
          </Table>
          {quarters.length > 0 ? (
            <Table title="Quarters" periods={quarters}>
              Companies do not report the fourth quarter by itself, so it is not here.
              Many give cash flow only since the start of the year. For the second and
              third quarter this app then takes away the months before. Growth is against
              the same quarter a year before.
            </Table>
          ) : (
            <Note>
              {company.reports === "foreign"
                ? "This company reports in full once a year, so there are no quarters."
                : "The SEC's data has no quarters for this company."}
            </Note>
          )}
        </>
      ) : (
        <Reading>
          <p>{whyEmpty(reading)}</p>
        </Reading>
      )}
      {latest.length > 0 && <Latest reports={latest} />}
    </>
  );
}

function whyEmpty(reading: LastReading | null): string {
  if (reading?.coverage === "unsupported") {
    return "This company reports under IFRS, a set of accounting names this app cannot read yet. Its reports are listed below.";
  }
  if (reading?.coverage === "none") {
    return "The SEC's data has no figures for this company that this app can use.";
  }
  return "No figures yet. Refresh reads them from the SEC, which takes a few seconds.";
}

const FAILED: Record<NonNullable<LastReading["problem"]>, ReactNode> = {
  no_contact: (
    <>
      The SEC asks who is reading. Add the line{" "}
      <code className="font-mono">SEC_CONTACT=</code> with an email address you are happy
      to send to the SEC to the file <code className="font-mono">.env</code>, then run{" "}
      <code className="font-mono">make start</code>.
    </>
  ),
  unreachable: "The SEC did not answer in time. Try again later.",
  refused: "The SEC refused the request. Wait a while before trying again.",
  unknown_company:
    "The SEC has no company with this number. Correct its sec_id in your company list, then run make start.",
  odd: "The SEC's answer could not be used, so nothing of it was kept.",
};

function Failed({ reading }: { reading: LastReading }) {
  return (
    <p
      role="status"
      className="border-b border-bad/40 bg-bad/10 px-4 py-2 text-sm sm:px-6"
    >
      <strong className="font-semibold text-bad">
        The reports refresh of <Time at={reading.tried_at} /> failed.
      </strong>{" "}
      {reading.problem && FAILED[reading.problem]}{" "}
      {reading.read_at && (
        <>
          What you see is from <Time at={reading.read_at} />.
        </>
      )}
    </p>
  );
}

function Late({ reports }: { reports: ReportLink[] }) {
  return reports.map((report) => (
    <Note key={report.url}>
      The figures of a newer report are not in the SEC&apos;s data yet:{" "}
      <ReportAnchor report={report} />.
    </Note>
  ));
}

function YearChart({ years }: { years: Period[] }) {
  const currency = years.flatMap((year) => year.sales ?? year.net_profit ?? [])[0]
    ?.currency;
  if (!currency) return null;
  return <FiguresChart years={years} currency={currency} digits={digitsFor(years)} />;
}

const EDGE = "first:pl-4 last:pr-4 sm:first:pl-6 sm:last:pr-6";

function Table(props: { title: string; periods: Period[]; children?: ReactNode }) {
  const { title, periods, children } = props;
  const digits = digitsFor(periods);
  const values = periods.flatMap((period) =>
    MEASURES.flatMap(([key]) => period[key] ?? []),
  );
  const currencies = [...new Set(values.map((value) => value.currency))];
  const row = "border-b border-line hover:bg-raised";
  const name = `${EDGE} sticky left-0 bg-ground py-1.5 pr-4 text-left font-normal`;
  return (
    <section aria-label={title} className="border-t border-line">
      <h2 className="px-4 pt-5 pb-2 text-sm font-semibold sm:px-6">
        {title}
        <span className="ml-3 font-normal text-dim">
          {currencies.join(" and ")} millions. Each figure opens its report.
        </span>
      </h2>
      <div
        className="overflow-x-auto"
        tabIndex={0}
        role="region"
        aria-label={`${title}, table`}
      >
        <table className="w-full text-sm whitespace-nowrap">
          <thead className="text-xs text-dim">
            <tr className="border-y border-line bg-panel">
              <th scope="col" className={`${EDGE} sticky left-0 bg-panel text-left`}>
                <span className="sr-only">Figure</span>
              </th>
              {periods.map((period) => (
                <th
                  key={period.label}
                  scope="col"
                  className={`${EDGE} px-3 py-1.5 text-right font-medium`}
                >
                  <span className="font-mono text-ink">{period.label}</span>
                  <span className="block font-normal">
                    {period.end ? `to ${day(period.end)}` : "no figures"}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {MEASURES.map(([key, label]) => (
              <tr key={key} className={row}>
                <th scope="row" className={name}>
                  {label}
                </th>
                {periods.map((period) => (
                  <Cell key={period.label}>
                    <Shown
                      value={period[key]}
                      digits={digits}
                      many={currencies.length > 1}
                    />
                  </Cell>
                ))}
              </tr>
            ))}
            {(
              [
                ["sales_growth", "Sales growth"],
                ["operating_margin", "Operating margin"],
              ] as const
            ).map(([key, label]) => (
              <tr key={key} className={row}>
                <th scope="row" className={name}>
                  {label} <span className="text-xs text-dim">calculated</span>
                </th>
                {periods.map((period) => (
                  <Cell key={period.label}>
                    <Calculated ratio={period[key]} />
                  </Cell>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {children && <Note>{children}</Note>}
    </section>
  );
}

function Cell({ children }: { children: ReactNode }) {
  return (
    <td className={`${EDGE} px-3 py-1.5 text-right align-top font-mono`}>{children}</td>
  );
}

function Shown(props: {
  value: Value | null | undefined;
  digits: number;
  many: boolean;
}) {
  const { value, digits, many } = props;
  if (!value) return <Missing>not found</Missing>;
  if (value.calculated_from.length > 0) return <Worked {...props} value={value} />;
  const { report } = value;
  return (
    <>
      <a
        href={report.url}
        target="_blank"
        rel="noreferrer"
        title={`${inFull(value)}, from the ${report.form} of ${day(report.filed_on)}`}
        className="underline decoration-faint underline-offset-4 hover:decoration-accent"
      >
        {many && `${value.currency} `}
        {inMillions(value.value, digits)}
      </a>
      {value.corrected && (
        <span
          className="block font-sans text-xs text-accent"
          title="An earlier report gave another value"
        >
          corrected
        </span>
      )}
    </>
  );
}

/** A value that no report gives: what it is calculated from opens instead. */
function Worked(props: { value: Value; digits: number; many: boolean }) {
  const { value, digits, many } = props;
  return (
    <>
      {many && `${value.currency} `}
      {inMillions(value.value, digits)}
      <details className="ml-auto font-sans text-xs text-dim max-sm:w-32 max-sm:whitespace-normal">
        <summary className="cursor-pointer">calculated</summary>
        {value.calculated_from.map((part, at) => (
          <span key={part.id} className="block">
            {at > 0 && "less "}
            {partName(part)}{" "}
            <a
              href={part.report.url}
              target="_blank"
              rel="noreferrer"
              title={`From the ${part.report.form} of ${day(part.report.filed_on)}`}
              className="font-mono text-ink underline decoration-faint underline-offset-4 hover:decoration-accent"
            >
              {inMillions(part.value, digits)}
            </a>
          </span>
        ))}
      </details>
      {value.corrected && (
        <span
          className="block font-sans text-xs text-accent"
          title="An earlier report gave another value for a part of it"
        >
          corrected
        </span>
      )}
    </>
  );
}

const WHY: Record<NonNullable<Ratio["why"]>, string> = {
  missing: "not found",
  not_meaningful: "not meaningful",
  not_comparable: "not comparable",
};

function Calculated({ ratio }: { ratio: Ratio }) {
  if (ratio.value !== null) return percent(ratio.value);
  return <Missing>{WHY[ratio.why ?? "missing"]}</Missing>;
}

function Missing({ children }: { children: ReactNode }) {
  return <span className="font-sans text-xs text-dim">{children}</span>;
}

function Note({ children }: { children: ReactNode }) {
  return <p className="max-w-[80ch] px-4 py-3 text-sm text-dim sm:px-6">{children}</p>;
}

function Latest({ reports }: { reports: ReportLink[] }) {
  return (
    <section
      aria-label="Latest reports"
      className="border-t border-line px-4 py-5 sm:px-6"
    >
      <h2 className="mb-2 text-sm font-semibold">Latest reports</h2>
      <ul className="space-y-1.5 text-sm">
        {reports.map((report) => (
          <li key={report.url}>
            <ReportAnchor report={report} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function ReportAnchor({ report }: { report: ReportLink }) {
  return (
    <>
      <a
        href={report.url}
        target="_blank"
        rel="noreferrer"
        className="underline decoration-faint underline-offset-4 hover:decoration-accent"
      >
        {report.form}
        {report.period_end && ` for the period to ${day(report.period_end)}`}
      </a>
      <span className="text-dim">, filed {day(report.filed_on)}</span>
    </>
  );
}
