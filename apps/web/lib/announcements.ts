// The words for a company's announcements on the screen.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type AnnouncementList = Schemas["AnnouncementList"];
export type AnnouncementRow = Schemas["AnnouncementRow"];
export type AnnouncementPage = Schemas["AnnouncementPage"];
export type AnnouncementDocument = Schemas["ShownDocument"];
type Problem = NonNullable<AnnouncementRow["problem"]>;

/** What the SEC's item numbers of form 8-K mean, in short. */
const ITEMS: Record<string, string> = {
  "1.01": "Important contract",
  "1.02": "Contract ended",
  "1.03": "Bankruptcy",
  "1.04": "Mine safety",
  "1.05": "Cyber attack",
  "2.01": "Purchase or sale completed",
  "2.02": "Results",
  "2.03": "New debt",
  "2.04": "Debt due early",
  "2.05": "Closures or job cuts",
  "2.06": "Write-down",
  "3.01": "Listing at risk or moved",
  "3.02": "New shares sold privately",
  "3.03": "Shareholder rights",
  "4.01": "Change of auditor",
  "4.02": "Earlier accounts not reliable",
  "5.01": "Change of control",
  "5.02": "Directors and managers",
  "5.03": "Company rules or financial year",
  "5.04": "Employee share plan",
  "5.05": "Code of ethics",
  "5.07": "Shareholder vote",
  "5.08": "Shareholder nominations",
  "7.01": "Shared with investors",
  "8.01": "Other news",
};

/** What kind it is. 9.01 only says that something is attached, so it counts when alone. */
export function kindOf({ form, items }: AnnouncementRow): string {
  const said = items.filter((item) => item !== "9.01");
  const words = said.map((item) => ITEMS[item] ?? `Item ${item}`);
  const kind =
    words.join(", ") || (items.length > 0 ? "Attachments only" : "Kind not stated");
  return form.endsWith("/A") ? `${kind} (correction)` : kind;
}

export const FAILED: Record<Problem, string> = {
  no_contact: "The SEC asks who is reading, and SEC_CONTACT in the file .env is empty.",
  unreachable: "The SEC did not answer in time.",
  refused: "The SEC refused the request. Wait a while before trying again.",
  unknown_company:
    "The SEC has no company with this number. Correct its sec_id in your company list, then run make start.",
  odd: "The SEC's answer could not be used, so nothing of it was kept.",
};

export const WHY_NOT: Record<NonNullable<AnnouncementDocument["why_not"]>, string> = {
  format: "It is a PDF or another kind of file that this app does not read.",
  large: "It is larger than this app takes in.",
  no_text: "It holds pictures, or no text at all.",
  broken: "Its page is damaged or built in a way that this app cannot follow.",
};

/** "Main page", or "Exhibit 99.1". */
export function nameOf(document: AnnouncementDocument): string {
  const number = /^EX-(99.*)$/i.exec(document.kind)?.[1];
  return number ? `Exhibit ${number}` : "Main page";
}
