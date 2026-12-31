"""Finds the main parts of a report in its blocks: the business, the risks, management's view.

Pure: no network, no database. A report has no fixed structure, only a fixed list of items, so a
part begins where the item's number and its title stand together, and ends at the next item. The
same line also stands in the table of contents and in other places. When it is not clear which
one begins the part, or where the part ends, the part is not found. Nothing is guessed.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from typing import NamedTuple

from floor.sources.company_reports import Part, PartName, Passage, ReportText, SourceError
from floor.sources.report_cover import cover_of
from floor.sources.report_page import Link, Page, page_of
from floor.sources.report_tables import Block

# Raise this when a change here or in report_page.py can give a stored report other passages.
# The report is then read once more, as a new edition. The old one stays, with its numbers.
RULES = 1

MANAGEMENT = r"MANAGEMENT ?'?S'? DISCUSSION|MD&A"
RISKS = r"(CERTAIN )?RISK FACTORS"


class Item(NamedTuple):
    key: str
    number: str
    title: str  # what its title begins with


def items(*lines: tuple[str, str, str]) -> tuple[Item, ...]:
    return tuple(Item(*line) for line in lines)


# In the order in which the SEC lists them in each form.
ANNUAL = items(
    ("1", "1", r"(DESCRIPTION OF |OUR |THE )?(COMPANY'S )?BUSINESS"),
    ("1A", "1A", RISKS),
    ("1B", "1B", r"UNRESOLVED"),
    ("1C", "1C", r"CYBER ?-?SECURITY"),
    ("2", "2", r"(DESCRIPTION OF |OUR )?PROPERT"),
    ("3", "3", r"LEGAL"),
    ("4", "4", r"MINE SAFETY|\(?REMOVED|\(?RESERVED|SUBMISSION"),
    ("5", "5", r"MARKET"),
    ("6", "6", r"\W?RESERVED|SELECTED|\W?REMOVED"),
    ("7", "7", MANAGEMENT),
    ("7A", "7A", r"QUANTITATIVE|QUALITATIVE|DISCLOSURES? ABOUT MARKET|MARKET RISK"),
    ("8", "8", r"(CONSOLIDATED )?FINANCIAL STATEMENTS"),
    ("9", "9", r"CHANGES IN"),
    ("9A", "9A", r"(EVALUATION OF )?(DISCLOSURE )?CONTROLS"),
    ("9B", "9B", r"OTHER"),
    ("9C", "9C", r"DISCLOSURES? REGARDING"),
    ("10", "10", r"DIRECTORS"),
    ("11", "11", r"EXECUTIVE"),
    ("12", "12", r"SECURITY"),
    ("13", "13", r"CERTAIN"),
    ("14", "14", r"PRINCIPAL"),
    ("15", "15", r"EXHIBIT"),
    ("16", "16", r"FORM 10-?K"),
)
QUARTERLY = items(
    ("I1", "1", r"(CONDENSED |CONSOLIDATED |UNAUDITED |INTERIM )*FINANCIAL (STATEMENTS|INFO)"),
    ("I2", "2", MANAGEMENT),
    ("I3", "3", r"QUANTITATIVE|QUALITATIVE|DISCLOSURES? ABOUT MARKET|MARKET RISK"),
    ("I4", "4", r"(DISCLOSURE )?CONTROLS"),
    ("II1", "1", r"LEGAL"),
    ("II1A", "1A", RISKS),
    ("II2", "2", r"UNREGISTERED|ISSUER|CHANGES IN SEC|RECENT SALES|PURCHASES|REPURCHASE"),
    ("II3", "3", r"DEFAULT"),
    ("II4", "4", r"MINE SAFETY|\(?REMOVED|\(?RESERVED|SUBMISSION"),
    ("II5", "5", r"OTHER"),
    ("II6", "6", r"EXHIBIT"),
)
FOREIGN = items(
    ("1", "1", r"IDENTITY"),
    ("2", "2", r"OFFER"),
    ("3", "3", r"KEY INFO"),
    ("3D", "3D", RISKS),
    ("4", "4", r"INFORMATION (ON|ABOUT)"),
    ("4A", "4A", r"UNRESOLVED"),
    ("5", "5", r"OPERATING (AND|&) FINANCIAL REVIEW"),
    ("6", "6", r"DIRECTORS"),
    ("7", "7", r"MAJOR"),
    ("8", "8", r"FINANCIAL INFO"),
    ("9", "9", r"THE (OFFER|LISTING)|OFFER"),
    ("10", "10", r"ADDITIONAL"),
    ("11", "11", r"QUANTITATIVE|QUALITATIVE"),
    ("12", "12", r"DESCRIPTION"),
    ("13", "13", r"DEFAULT"),
    ("14", "14", r"MATERIAL"),
    ("15", "15", r"(DISCLOSURE )?CONTROLS"),
    ("16", "16", r"\W?RESERVED"),
    ("17", "17", r"FINANCIAL STATEMENTS|CONSOLIDATED"),
    ("18", "18", r"FINANCIAL STATEMENTS|CONSOLIDATED"),
    ("19", "19", r"EXHIBIT"),
)

# Which item each part is, by the form's family.
PARTS: dict[str, tuple[tuple[Item, ...], dict[PartName, str]]] = {
    "10-K": (ANNUAL, {"business": "1", "risks": "1A", "management": "7"}),
    "10-Q": (QUARTERLY, {"management": "I2", "risks": "II1A"}),
    "20-F": (FOREIGN, {"business": "4", "risks": "3D", "management": "5"}),
}

ITEM = re.compile(
    r"(?:PART (?:IV|I{1,3})\b[ ,.:;/|-]*)?ITEMS? ?(?P<number>\d{1,2})"
    r"(?: ?\.? ?\(?(?P<letter>[A-K])\)?(?![A-Z'&]))?"
    r"(?P<more>(?:[ .,]*(?:AND|&|,|-)[ .]*(?:ITEM )?\d{1,2}(?: ?[A-C]\b)?)*)"
    r"[ .:;|)-]*(?P<title>.*)"
)
SUB_RISKS = re.compile(rf"(?:3 ?\.? ?\(?D\b|3\.\d{{1,2}}\b|\(?D ?[.):-])[ .):-]*{RISKS}\W*(?:\d+)?")
FIRST_SECTION = re.compile(
    r"(?:3 ?\.? ?\(?A\b|\(?A ?[.):-])[ .):-]*\W?(RESERVED|SELECTED|REMOVED|DIRECTORS|NOT APPLIC)"
)
# The rest of a title, on a line of its own.
TITLE_GOES_ON = re.compile(r"(OF|AND|FINANCIAL CONDITION|CONDITION|RESULTS OF|OPERATIONS)\b")
AFTER_TITLE = 220  # signs that a title may have after its first words

# A part this short that uses such words only says where its text is.
ONLY_A_REFERENCE = 2_000
REFERENCE = re.compile(
    r"by reference|\bpages? \d|\b(see|refer to|reference is made|set forth|discuss|describe|"
    r"included|contained|presented|found|appears?|discussed|described|disclosed|reported|provided|information)\b"
    r"[^.]{0,120}?(\b(10-K|annual report|items? \d|exhibit|section|heading|caption|headed|"
    r"entitled|titled|table of contents|notes? \d)|[\u201c\"])",
    re.IGNORECASE,
)
# And one this short is only believed when it says why there is nothing more.
NOTHING_MORE = re.compile(r"no (material )?changes?|^\W*(none|n/a)\b", re.IGNORECASE)
NOT_REQUIRED = re.compile(r"not (required|applicable)|smaller reporting", re.IGNORECASE)
A_REPORT = 20_000  # a shorter page without any of the parts is something else
RIVAL = 0.2  # another stretch with this part of the longest one's text could be the part too
SMALL = 1_500


class Mark(NamedTuple):
    """A line that names an item."""

    at: int
    key: str
    after: int  # the first block after the heading
    rest: str  # text of the part that stands in the heading's own block
    titled: bool  # it is the item's own title, not one of a section inside it
    sure: bool = True  # False: the item's number, with a title that is not the item's
    numbered: bool = True  # False: only the table of contents says that this is the item


def plain(text: str) -> str:
    text = text.upper()
    for signs, to in (
        ("\u2018\u2019\u201b\u0060\u00b4\u02bc", "'"),
        ("\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u2022\u00b7", "-"),
    ):
        for sign in signs:
            text = text.replace(sign, to)
    return text


def family_of(form: str) -> str | None:
    base = form.removesuffix("/A")
    if base in ("10-K", "10-KT", "10-K405"):
        return "10-K"
    if base in ("10-Q", "10-QT"):
        return "10-Q"
    return "20-F" if base == "20-F" else None


def named(text: str, order: tuple[Item, ...]) -> tuple[str, str, bool, int] | None:
    """The item a line names: its key, its title as written, whether it is the item's own title,
    and where the title begins. An empty title: the line has only the number."""
    upper = plain(text)
    if len(upper) != len(text):  # a letter whose capital is two letters
        return None
    found = ITEM.match(upper)
    if not found:
        return None
    number, letter, title = found["number"], found["letter"] or "", found["title"]
    begins = found.start("title")
    own = [item for item in order if item.number == number + letter]
    if not own and letter:
        # A section of an item, such as 4.B or 5.A of form 20-F.
        inside = [item for item in order if item.number == number]
        if order is FOREIGN and inside and len(text) < 150:
            return inside[0].key, text[begins:], False, begins
        return None
    if not title:
        return (own[0].key if len(own) == 1 else f"?{number}{letter}"), "", True, begins
    for item in own:
        if re.match(item.title, title):
            return item.key, text[begins:], True, begins
    if order is FOREIGN and letter and own and "STAFF" not in title and len(text) < 150:
        # "Item 4.A History" is a section of item 4, and not item 4A.
        inside = [item for item in order if item.number == number]
        return inside[0].key, text[begins:], False, begins
    return None


def marks_of(page: Page, order: tuple[Item, ...]) -> tuple[list[Mark], set[int]]:
    """The headings of the items, and the lines that only repeat one on top of a page."""
    found: dict[int, Mark] = {}
    blocks = page.blocks
    at = 0
    last: str | None = None
    while at < len(blocks):
        mark = with_whole_title(mark_at(blocks, at, order), blocks)
        mark = mark or unsure_at(blocks, at, order, last)
        if mark and is_mention(mark, page):
            mark = None  # the end of the sentence before it, such as "as reported under"
        if mark:
            found[at] = mark
            last = mark.key
            at = max(mark.after, at + 1)
        else:
            at += 1
    for mark in linked(page, order):
        if not any(place in found for place in range(mark.at - 2, mark.at + 3)):
            found[mark.at] = mark
    if len(found) > MAX_MARKS:
        raise ValueError("too many lines name an item")
    heads = page_heads(list(found.values()), blocks)
    marks = [found[at] for at in sorted(found) if at not in heads]
    return with_risks(marks, heads, blocks, order)


def is_cut(block: Block) -> bool:
    """A paragraph that stops in the middle of a sentence."""
    text = block.text
    return (
        block.kind == "text" and len(text) >= 100 and bool(re.search(r"[a-z,\u2013\u2014-]$", text))
    )


def is_mention(mark: Mark, page: Page) -> bool:
    """The rest of the sentence above it, and not a heading or the top of a page."""
    block = page.blocks[mark.at]
    if not mark.at or block.bold or on_top(mark.at, page) or not is_cut(page.blocks[mark.at - 1]):
        return False
    return block.text.endswith(".") or not (mark.titled and mark.sure)


def with_whole_title(mark: Mark | None, blocks: tuple[Block, ...]) -> Mark | None:
    """A long title can go on in the next line."""
    if mark is None or mark.rest or not mark.titled or mark.after == len(blocks):
        return mark
    following = blocks[mark.after]
    is_rest = following.kind == "heading" and TITLE_GOES_ON.match(plain(following.text))
    if is_rest and is_title(following.text):
        return mark._replace(after=mark.after + 1)
    return mark


A_MENTION = re.compile(r"(\d|OF|IN|TO|FOR|ABOVE|BELOW|HAS|IS|AND|OR|WAS|WERE|ARE)\b")


def unsure_at(
    blocks: tuple[Block, ...], at: int, order: tuple[Item, ...], last: str | None
) -> Mark | None:
    """A heading with an item's number and another title than the item's. The part before it ends
    here, but it is not clear that this is the item, so nothing is found under it."""
    block = blocks[at]
    text = plain(block.text)
    found = ITEM.match(text) if block.kind != "table" and len(text) <= 150 else None
    if not found or len(text) != len(block.text) or A_MENTION.match(found["title"]):
        return None
    if block.kind != "heading" and not (
        found["title"] and is_title(block.text[found.start("title") :])
    ):
        return None
    number = found["number"] + (found["letter"] or "")
    keys = [item.key for item in order]
    own = [item.key for item in order if item.number == number]
    if not own:
        return None
    if at + 1 < len(blocks) and blocks[at + 1].kind == "heading":
        # The company's name can stand between the number and the title.
        following = plain(blocks[at + 1].text)
        for item in order:
            if item.number == number and re.match(item.title, following):
                return Mark(at, item.key, at + 2, "", True)
    # In form 10-Q some numbers are there twice. The items follow each other.
    after = keys.index(last) if last else -1
    key = next((key for key in own if keys.index(key) >= after), own[0])
    return Mark(at, key, at + 1, "", True, sure=False)


PAGE_HEADS = 3
MAX_MARKS = 2_000  # more lines that name an item than any report has


def page_heads(marks: list[Mark], blocks: tuple[Block, ...]) -> set[int]:
    """A thin line with the item's name on top of its pages can stand above the end of the item
    before. Where the item also has a heading in bold, only that counts."""
    bold = {mark.key for mark in marks if blocks[mark.at].bold}
    thin = [mark for mark in marks if not blocks[mark.at].bold]
    often = Counter(mark.key for mark in thin)
    return {mark.at for mark in thin if mark.key in bold and often[mark.key] >= PAGE_HEADS}


def mark_at(blocks: tuple[Block, ...], at: int, order: tuple[Item, ...]) -> Mark | None:
    block = blocks[at]
    if block.kind == "table":
        return None
    name = named(block.text, order)
    if name is None:
        return None
    key, title, titled, begins = name
    if title:
        rest = after_title(block, begins, titled)
        return None if rest is None else Mark(at, key, at + 1, rest, titled)
    # Only the number. The title has to come right after it.
    if at + 1 == len(blocks) or blocks[at + 1].kind == "table":
        return None
    following = blocks[at + 1]
    numbers = {item.key for item in order if item.key == key or f"?{item.number}" == key}
    for item in order:
        if item.key in numbers and re.match(item.title, plain(following.text)):
            rest = after_title(following, 0, True)
            return None if rest is None else Mark(at, item.key, at + 2, rest, True)
    return None


# The titles as the forms give them. A line with the number of an item and only words of these is
# a title. Any other is a sentence about the item.
TITLES: dict[tuple[Item, ...], dict[str, str]] = {
    ANNUAL: {
        "1": "business",
        "1A": "risk factors",
        "1B": "unresolved staff comments",
        "1C": "cybersecurity cyber security",
        "2": "description of properties property",
        "3": "legal proceedings",
        "4": "mine safety disclosures submission of matters to a vote of security holders",
        "5": "market for registrant's common equity related stockholder shareholder matters and "
        "issuer purchases of equity securities stock",
        "6": "selected consolidated financial data",
        "7": "management's discussion and analysis of financial condition and results of "
        "operations",
        "7A": "quantitative and qualitative disclosures about market risk",
        "8": "financial statements and supplementary data",
        "9": "changes in and disagreements with accountants on accounting and financial disclosure",
        "9A": "evaluation of disclosure controls and procedures",
        "9B": "other information",
        "9C": "disclosure regarding foreign jurisdictions that prevent inspections",
        "10": "directors executive officers and corporate governance of the registrant",
        "11": "executive compensation",
        "12": "security ownership of certain beneficial owners and management and related "
        "stockholder shareholder matters",
        "13": "certain relationships and related party transactions and director independence",
        "14": "principal accountant accounting fees and services",
        "15": "exhibits and financial statement schedules",
        "16": "form summary",
    },
    QUARTERLY: {
        "I1": "financial statements information",
        "I2": "management's discussion and analysis of financial condition and results of "
        "operations",
        "I3": "quantitative and qualitative disclosures about market risk",
        "I4": "disclosure controls and procedures",
        "II1": "legal proceedings",
        "II1A": "risk factors",
        "II2": "unregistered sales of equity securities and use of proceeds issuer purchases "
        "repurchases of equity securities recent changes in",
        "II3": "defaults upon senior securities",
        "II4": "mine safety disclosures submission of matters to a vote of security holders",
        "II5": "other information",
        "II6": "exhibits and reports on form",
    },
    FOREIGN: {
        "1": "identity of directors senior management and advisers",
        "2": "offer statistics and expected timetable",
        "3": "key information",
        "3D": "risk factors",
        "4": "information on about the company",
        "4A": "unresolved staff comments",
        "5": "operating and financial review and prospects",
        "6": "directors senior management and employees",
        "7": "major shareholders and related party transactions",
        "8": "financial information",
        "9": "the offer and listing",
        "10": "additional information",
        "11": "quantitative and qualitative disclosures about market risk",
        "12": "description of securities other than equity securities",
        "13": "defaults dividend arrearages and delinquencies",
        "14": "material modifications to the rights of security holders and use of proceeds",
        "15": "disclosure controls and procedures",
        "17": "consolidated financial statements",
        "18": "consolidated financial statements",
        "19": "exhibits",
    },
}
# Words that a company may put into any of them.
ALSO = frozenset(
    "a and company company's condensed consolidated continued corporation in interim of our "
    "registrant's the to unaudited".split()
)
# And those of the sections of form 20-F, and of some companies' own longer titles.
TITLE_WORDS = ALSO.union(
    *(title.split() for titles in TITLES.values() for title in titles.values()),
    "affiliates board capital comments development equipment history liquidity organizational "
    "overview patents plants practices research resources review reviews share staff stockholders "
    "stockholder's structure trend with".split(),
) - {"our"}


def after_title(block: Block, begins: int, titled: bool) -> str | None:
    """The text behind the title in the same block; None when the line is a sentence that only
    mentions the item."""
    title = block.text[begins:]
    if len(title) <= AFTER_TITLE and is_title(title):
        return ""
    if not titled:
        return "" if block.kind == "heading" else None
    # A heading that runs on into its text: the heading is bold, or in capitals, or a sentence.
    if begins < block.bold < len(block.text) and is_title(block.text[begins : block.bold]):
        return block.text[block.bold :].lstrip(" .:-\u2013\u2014")
    if found := re.match(r"[^a-z]{8,}(?=[A-Z][a-z]|[A-Z] )", title):
        return title[found.end() :].strip()
    found = re.match(r"([^.\u2013\u2014]{4,150})(\.| [\u2013\u2014])\s*(?=[A-Z\u201c\"])", title)
    if found and is_title(found[1]) and not re.search(r"\d", found[1]):
        return title[found.end() :].strip()
    return None


def is_title(text: str) -> bool:
    """ "Risk Factors for a discussion of ..." only mentions the item."""
    small = re.findall(r"(?<![\w'])[a-z][a-z']*", text.replace("\u2019", "'"))
    return all(word in TITLE_WORDS for word in small)


def linked(page: Page, order: tuple[Item, ...]) -> Iterator[Mark]:
    """Where the table of contents says an item begins, and its title is really there, although
    without the item's number."""
    at_place: dict[str, int] = {}
    for at, block in enumerate(page.blocks):
        for place in block.places:
            at_place.setdefault(place, at)
    for link in page.links:
        name = named_in(link, order)
        start = at_place.get(link.to)
        if name is None or start is None or start <= link.block:
            continue
        for at in range(start, min(start + 3, len(page.blocks))):
            block = page.blocks[at]
            if block.kind != "heading":
                continue
            # The number can stand there without the word "Item".
            if is_only_title(order, name, re.sub(r"^\d{1,2}[A-C]?[.):]? ", "", block.text)):
                yield Mark(at, name, at + 1, "", True, numbered=False)
                break


def is_only_title(order: tuple[Item, ...], key: str, text: str) -> bool:
    """ "Business Organization" is a section of the business, and not its title."""
    text = plain(text)
    begins = next(item.title for item in order if item.key == key)
    if not re.match(begins, text):
        return False
    if re.fullmatch(rf"({begins})\W*", text):
        return True
    words = re.findall(r"[a-z][a-z']*", text.lower())
    own = ALSO.union(TITLES[order].get(key, "").split())
    return all(word in own for word in words)


def named_in(link: Link, order: tuple[Item, ...]) -> str | None:
    name = named(link.row, order)
    return name[0] if name and name[1] and name[2] else None


def with_risks(
    marks: list[Mark], heads: set[int], blocks: tuple[Block, ...], order: tuple[Item, ...]
) -> tuple[list[Mark], set[int]]:
    """In form 20-F the risks are the last section of item 3, often without the item's number."""
    if order is not FOREIGN:
        return marks, heads
    found: list[Mark] = []
    heads = set(heads)
    place = 0
    while place < len(marks):
        run = [marks[place]]
        if run[0].key in ("3", "3D"):
            for mark in marks[place + 1 :]:
                if mark.key not in ("3", "3D"):
                    break
                run.append(mark)
        place += len(run)
        end = marks[place].at if place < len(marks) else len(blocks)
        risks = next((mark for mark in run if mark.key == "3D"), None)
        if run[0].key == "3" and (risks is None or not blocks[risks.at].bold):
            if blocks[run[0].at].bold:  # then plain lines do not end the item
                bold = (one.at for one in marks[place:] if blocks[one.at].bold)
                end = next(bold, len(blocks))
            at = risks_in(run[0].after, end, blocks)
            # "Item 3.D" can also stand on top of the pages, or in a sentence of its own.
            if at and (risks is None or blocks[at].bold or at < risks.at):
                risks = Mark(at, "3D", at + 1, "", True)
        if risks is None:
            found += run
            continue
        # Item 3 named again inside its last section is only the top of a page.
        heads |= {mark.at for mark in run if mark.key == "3" and mark.titled and mark.at > risks.at}
        found += [mark for mark in run if mark.at < risks.at] + [risks]
        found += [mark for mark in run if mark.key == "3D" and mark.at > risks.at]
    return sorted(found), heads


def risks_in(start: int, end: int, blocks: tuple[Block, ...]) -> int | None:
    lines = [
        (at, plain(blocks[at].text))
        for at in range(start, end)
        if blocks[at].kind != "table" and len(blocks[at].text) <= 100
    ]
    # After a list of the sections, they begin again with the first one.
    firsts = [at for at, text in lines if FIRST_SECTION.match(text)]
    listed = max(firsts, default=start - 1)
    lettered = [at for at, text in lines if SUB_RISKS.fullmatch(text) and at > listed]
    bold = [at for at in lettered if blocks[at].bold]
    if bold and bold[0] != lettered[0]:
        return bold[0] if size_of(blocks, lettered[0], bold[0]) <= MOVED else None
    unlettered = [at for at, text in lines if re.fullmatch(rf"{RISKS}\W*", text)]
    # Without its letter, only a line that stands there once is surely the heading.
    if lettered or len(unlettered) == 1:
        return (lettered or unlettered)[0]
    return None


A_SECTION = 500  # less text than this under an item is not its first section
MOVED = 8_000  # an item's name can stand this far above the item itself


def size_of(blocks: tuple[Block, ...], start: int, end: int) -> int:
    return sum(len(block.text) for block in blocks[start:end])


def on_top(at: int, page: Page) -> bool:
    """The line is among the first on a page of the paper."""
    return any(place in page.breaks for place in range(at - 2, at + 1))


class Group(NamedTuple):
    """Marks of one item with no other item between them."""

    key: str
    marks: tuple[Mark, ...]
    start: int | None  # which of them begins the item, when that is clear
    bold: bool


def groups_of(marks: list[Mark], page: Page) -> list[Group]:
    runs: list[list[Mark]] = []
    for mark in marks:
        if runs and runs[-1][0].key == mark.key:
            runs[-1].append(mark)
        else:
            runs.append([mark])
    # Under the item's own heading, a line that the contents lead to is one of its sections.
    runs = [[mark for mark in run if mark.numbered or not run[0].numbered] for run in runs]
    return [
        Group(
            *(run[0].key, tuple(run), start_in(run, page)),
            any(page.blocks[mark.at].bold for mark in run),
        )
        for run in runs
    ]


def start_in(run: list[Mark], page: Page) -> int | None:
    """The first mark, unless it is only the top of a page, or a line that names the item."""
    first = run[0]
    if not first.titled:
        # The item's own heading is not there. Its first section can stand for it, no other.
        found = ITEM.match(plain(page.blocks[first.at].text))
        return 0 if found and found["letter"] == "A" else None
    section = next((mark for mark in run if not mark.titled), None)
    if section and size_of(page.blocks, first.after, section.at) < A_SECTION:
        found = ITEM.match(plain(page.blocks[section.at].text))
        if not found or found["letter"] != "A":
            return None  # what stands before that section is somewhere else
    tops = Counter(page.blocks[mark.at].text for mark in run if on_top(mark.at, page))
    repeated = {text for text, times in tops.items() if times >= PAGE_HEADS}
    if page.blocks[first.at].text in repeated and on_top(first.at, page):
        # The same line on top of every page, also of the one where the item before it ends.
        for at, mark in enumerate(run):
            is_head = page.blocks[mark.at].text in repeated and on_top(mark.at, page)
            if mark.titled and mark.sure and page.blocks[mark.at].bold and not is_head:
                return at if size_of(page.blocks, first.after, mark.at) <= MOVED else None
    later = next(
        (
            at
            for at, mark in enumerate(run[1:], 1)
            if mark.titled and mark.sure and page.blocks[mark.at].bold
        ),
        None,
    )
    if later is None:
        return 0
    second = run[later]
    top, second_top = on_top(first.at, page), on_top(second.at, page)
    if page.blocks[first.at].bold:
        same_page = page.breaks.isdisjoint(range(first.at + 1, second.at + 1))
        return later if top and same_page and not second_top else 0
    if second_top and top:
        # The top of a page, and right under it the heading.
        together = page.breaks.isdisjoint(range(first.at + 1, second.at + 1))
        return later if together else None
    if second_top and len(run) > PAGE_HEADS:
        return 0  # the bold ones are the tops of its pages
    return later if size_of(page.blocks, first.after, second.at) <= MOVED else None


class Stretch(NamedTuple):
    """From an item's heading to the next item's."""

    marks: tuple[Mark, ...]
    end: int | None  # None: not clear
    size: int
    sure: bool  # it has the item's own title
    next: str | None  # the item that ends it
    bold: bool  # its heading


def end_of(groups: list[Group], at: int, places: list[str]) -> int | None:
    """Which group ends this one: the nearest item that follows it in the form. Lines between
    them that name a still later item are only mentions, unless they look more like headings."""
    own = places.index(groups[at].key)
    after: list[int] = []
    for place in range(at + 1, len(groups)):
        if places.index(groups[place].key) <= own:
            if groups[at].bold and not groups[place].bold:
                continue  # under a heading in bold, a plain line that looks back is a mention
            break
        after.append(place)
    while after:
        # Under a heading in bold, the next one is in bold too. After a plain line, such as one of
        # the contents, the nearest counts.
        target = min(
            after,
            key=lambda place: (
                places.index(groups[place].key),
                groups[at].bold and not groups[place].bold,
            ),
        )
        between = [place for place in after if place < target]
        if not any(groups[place].bold for place in between):
            return target
        if groups[target].bold:
            return None
        after.remove(target)
    return None


def stretches_of(
    marks: list[Mark], page: Page, order: tuple[Item, ...]
) -> tuple[dict[str, list[Stretch]], set[int]]:
    """The stretches of each item, and the lines that only repeat an item's name."""
    groups = groups_of(marks, page)
    places = [item.key for item in order]
    ends = [end_of(groups, at, places) for at in range(len(groups))]
    mentions = {
        place for at, end in enumerate(ends) if end is not None for place in range(at + 1, end)
    }
    found: dict[str, list[Stretch]] = {}
    repeated: set[int] = set()
    for at, group in enumerate(groups):
        if at in mentions:
            continue
        repeated |= {mark.at for mark in group.marks[: group.start or 0]}
        mine = group.marks[group.start or 0 :]
        target = groups[end] if (end := ends[at]) is not None else None
        stop = groups[at + 1].marks[0].at if at + 1 < len(groups) else len(page.blocks)
        is_clear = group.start is not None and mine[0].sure
        if target and target.start is not None:
            stop = target.marks[target.start].at
        else:
            is_clear = False
        size = size_of(page.blocks, mine[0].after, stop) + len(mine[0].rest)
        found.setdefault(group.key, []).append(
            Stretch(
                *(mine, stop if is_clear else None, size, mine[0].sure),
                *(target.key if target else None, page.blocks[mine[0].at].bold > 0),
            )
        )
    return found, repeated


def chosen(mine: list[Stretch]) -> Stretch | None:
    """The one that is clearly the part itself, with a clear beginning and end. An item with the
    same number and another title, as in the statements at the end, is not a rival."""
    mine = [one for one in mine if one.sure]
    if not mine:
        return None
    best = max(mine, key=lambda one: one.size)
    if any(one is not best and one.size > max(SMALL, best.size * RIVAL) for one in mine):
        return None
    before = mine[: mine.index(best)]
    if not best.bold and any(one.bold and one.size > A_SECTION for one in before):
        return None  # it began above, under its heading, and this line only names it again
    return best if best.end is not None else None


NEXT_PART = re.compile(r"PARTS? (IV|I{1,3})\b")


def is_next_top(at: int, page: Page) -> bool:
    """A heading above the next item, with nothing of this part under it."""
    block = page.blocks[at]
    if block.kind != "heading":
        return False
    top = on_top(at, page) and not re.search(r"\b[a-z]+[.!?]$", block.text)
    return top or bool(NEXT_PART.match(plain(block.text)))


def part_of(
    name: PartName, stretch: Stretch | None, page: Page, heads: set[int], number: int
) -> Part:
    blocks = page.blocks
    if stretch is None or stretch.end is None:
        return Part(name, "not_found", "", "", ())
    first = stretch.marks[0]
    headings = {at for mark in stretch.marks if mark.titled for at in range(mark.at, mark.after)}
    rests = {mark.at: mark.rest for mark in stretch.marks if mark.rest}
    passages: list[Passage] = []
    end = stretch.end
    while end > first.after and is_next_top(end - 1, page):
        end -= 1
    for at in range(first.at, end):
        block = blocks[at]
        kind, text = block.kind, block.text
        if at in heads:
            continue
        if at in headings:
            if at not in rests:
                continue
            kind, text = "text", rests[at]
        passages.append(Passage(number + len(passages), kind, text, block.anchor))
    heading = " ".join(blocks[at].text for at in range(first.at, first.after))
    if first.rest:
        heading = heading.removesuffix(first.rest).strip()
    if not passages:
        return Part(name, "not_found", "", "", ())
    size = sum(len(one.text) for one in passages)
    said = " ".join(one.text for one in passages)
    is_short = size < ONLY_A_REFERENCE
    is_reference = (
        is_short
        and REFERENCE.search(said)
        and not NOT_REQUIRED.search(said)
        and all(one.kind != "table" for one in passages)  # that is a table of contents
    )
    is_enough = NOTHING_MORE.search(said) or NOT_REQUIRED.search(said)
    if is_short and not is_reference and not is_enough:
        return Part(name, "not_found", "", "", ())
    return Part(
        *(name, "elsewhere" if is_reference else "found", heading),
        *(blocks[first.at].anchor, tuple(passages)),
    )


def parts_of(
    picked: dict[PartName, Stretch | None], page: Page, heads: set[int]
) -> dict[PartName, Part]:
    """Their passages are numbered in the order of the report."""
    parts: dict[PartName, Part] = {}
    number = 1
    for name in sorted(picked, key=lambda one: (s := picked[one]) and s.marks[0].at or 0):
        parts[name] = part_of(name, picked[name], page, heads, number)
        number += len(parts[name].passages)
    return parts


def holds(order: tuple[Item, ...], keys: list[str], stretch: Stretch, page: Page) -> bool:
    end = stretch.end or 0
    for at in range(stretch.marks[0].after, end) if keys else ():
        block = page.blocks[at]
        if block.kind == "heading" and any(is_only_title(order, key, block.text) for key in keys):
            return size_of(page.blocks, at + 1, end) > ONLY_A_REFERENCE
    return False


def swallowed(
    parts: dict[PartName, Part],
    picked: dict[PartName, Stretch | None],
    wanted: dict[PartName, str],
    order: tuple[Item, ...],
    page: Page,
) -> list[PartName]:
    """Parts that run past the place of another one, which was not found, or past the title of
    another item without its number. So the text of two items is, or may be, in them."""
    places = [item.key for item in order]
    missing = [
        places.index(wanted[name]) for name, one in parts.items() if one.state == "not_found"
    ]
    found = []
    for name, stretch in picked.items():
        if stretch is None or stretch.next is None or parts[name].state != "found":
            continue
        first, last = places.index(wanted[name]), places.index(stretch.next)
        skipped = [item.key for item in order[first + 1 : last]]
        if any(first < one < last for one in missing) or holds(order, skipped, stretch, page):
            found.append(name)
    return found


def text_of(form: str, body: bytes, seconds: float = 60) -> ReportText:
    """The parts of one report. Raises SourceError for a page that is not a whole report, or that
    takes longer than `seconds` to read."""
    family = family_of(form)
    if family is None:
        raise ValueError(f"no rules for form {form}")
    try:
        page = page_of(body, seconds)
        order, wanted = PARTS[family]
        marks, heads = marks_of(page, order)
    except ValueError as error:
        raise SourceError("odd", f"the report's page: {error}") from None
    if not page.whole:
        raise SourceError("odd", "the report's page has no end")
    stretches, repeated = stretches_of(marks, page, order)
    heads |= repeated
    picked = {name: chosen(stretches.get(key, [])) for name, key in wanted.items()}
    parts = parts_of(picked, page, heads)
    for name in swallowed(parts, picked, wanted, order, page):
        picked[name] = None
    parts = parts_of(picked, page, heads)
    size = sum(len(block.text) for block in page.blocks)
    if size < A_REPORT and all(part.state == "not_found" for part in parts.values()):
        # Such as a page that says why the site does not answer.
        raise SourceError("odd", "the page is too short for a report, and has none of its parts")
    return ReportText(RULES, size, tuple(parts[n] for n in wanted), cover_of(body))
