"""What a report's page says about how a piece of text looks, as far as it matters here: can a
person see it, is it bold or raised, and where on the paper does it stand. Pure."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

NUMBER = re.compile(r"(-?\d{0,7}(?:\.\d{1,9})?)(px|pt|em|rem|%|in|cm|mm|pc|vw|vh)?")
HEX = re.compile(r"#([0-9a-f]{3}|[0-9a-f]{6})")
HEX_CLEAR = re.compile(r"#([0-9a-f]{3}0|[0-9a-f]{6}0[0-9a-f])")
RGB_SHARES = re.compile(r"rgba?\((\d{1,3})%,(\d{1,3})%,(\d{1,3})%\)")
HSL = re.compile(r"hsla?\([\d.]{1,8}(?:deg)?,?[\d.]{1,8}%,?([\d.]{1,8})%.{0,12}\)")
SCREEN = re.compile(
    r"@media\s*((only\s+)?(screen|all))?(\s*and)?\s*(\(\s*min-width\s*:\s*(\d{1,4})(\.\d+)?px\s*\))?\s*"
)
WIDE = 1280  # pixels of a usual screen
RGB = re.compile(r"rgba?\((\d{1,3}),(\d{1,3}),(\d{1,3})(?:[,/]([\d.]{1,8})%?)?\)")
SELECTOR = re.compile(r"([a-z][a-z0-9]*)?([.#][\w-]+|\[[\w-]+\])?")
LIGHT = 0xF0  # a colour with all three parts at least this is white to the eye
UNREADABLE = 2  # smaller letters than this, in points or pixels, are as good as hidden
FAR_AWAY = -999
MANY_RULES = 5000


@dataclass(frozen=True)
class Line:
    """Some reports are pages of single lines, each with its place on the paper."""

    top: float
    height: float


@dataclass(frozen=True)
class Look:
    """None: it says nothing, so what is around it decides."""

    hidden: bool = False
    size: Literal["none", "relative", "some"] | None = None
    color: Literal["white", "clear", "other"] | None = None
    dark: bool | None = None  # its background
    bold: bool | None = None
    raised: bool = False
    line: Line | None = None
    break_before: bool = False
    break_after: bool = False


PLAIN = Look()


def number(text: str) -> tuple[float, str] | None:
    found = NUMBER.fullmatch(text)
    if not found or found[1] in ("", "-"):
        return None
    return float(found[1]), found[2] or ""


def is_light(color: str) -> bool | None:
    """None: no colour that we know."""
    if color == "white":
        return True
    if found := HEX.fullmatch(color):
        digits = found[1] if len(found[1]) == 6 else "".join(one * 2 for one in found[1])
        return all(int(digits[at : at + 2], 16) >= LIGHT for at in (0, 2, 4))
    if found := HSL.fullmatch(color):
        return float(found[1].rstrip(".") or 0) >= 94 if found[1].count(".") < 2 else None
    if found := RGB_SHARES.fullmatch(color):
        return all(int(found[at]) >= 94 for at in (1, 2, 3))
    if found := RGB.fullmatch(color):
        return all(int(found[at]) >= LIGHT for at in (1, 2, 3))
    return None


def is_clear(color: str) -> bool:
    found = RGB.fullmatch(color)
    if color == "transparent" or HEX_CLEAR.fullmatch(color):
        return True
    return bool(found and found[4] and found[4].strip("0.") == "")


@lru_cache(maxsize=20_000)
def look_of(style: str) -> Look:
    """Of what is said twice, the last counts."""
    said: dict[str, str] = {}
    for one in re.sub(r"/\*.*?\*/", "", style.lower()).split(";"):
        name, _, value = one.partition(":")
        value = re.sub(r"(?<=[\d%])\s+(?=[\d.])", ",", value)  # "rgb(255 255 255)"
        said[name.strip()] = re.sub(r"\s+", "", value).removesuffix("!important")
    return Look(
        hidden=is_hidden(said),
        size=size_of(said),
        color=color_of(said.get("color")),
        dark=background_of(said),
        bold=bold_of(said),
        raised=is_raised(said),
        line=line_of(said),
        break_before=breaks(said, "before"),
        break_after=breaks(said, "after"),
    )


def is_hidden(said: dict[str, str]) -> bool:
    if said.get("display") == "none" or said.get("visibility") in ("hidden", "collapse"):
        return True
    if (opacity := number(said.get("opacity", ""))) and opacity[0] < 0.05:
        return True
    for name in ("left", "top", "text-indent", "margin-left", "margin-top"):
        if (place := number(said.get(name, ""))) and is_far(place):
            return True
    if said.get("overflow") == "hidden":
        for name in ("height", "width", "max-height", "max-width"):
            if (size := number(said.get(name, ""))) and size[0] == 0:
                return True
    if re.search(r"opacity\((0|0?\.0+|0%)\)", said.get("filter", "")):
        return True
    moved = number(re.split(",", said.get("translate", ""))[0])
    if moved and is_far(moved):
        return True
    if said.get("content-visibility") == "hidden" or number(said.get("scale", "")) == (0, ""):
        return True
    if re.search(
        r"translate(x|y|3d)?\((0,)?-\d{4}|translate[xy]?\(-?[1-9]\d0(0%|vw|vh)|translate[xy]?\(-\d{3}r?em",
        said.get("transform", ""),
    ):
        return True
    if re.search(r"scale[xy]?\(0*\.?0*[,)]", said.get("transform", "")):
        return True
    if re.match(r"inset\((100|[5-9]\d)(\.\d+)?%\)|circle\(0", said.get("clip-path", "")):
        return True
    clip = said.get("clip", "")
    return clip.startswith("rect(") and not re.search(r"[2-9]|1\d|auto", clip)


def is_far(place: tuple[float, str]) -> bool:
    """So far to the left or up that it is off the page."""
    amount, unit = place
    return amount <= (-90 if unit in ("em", "rem", "vw", "vh") else FAR_AWAY)


def size_of(said: dict[str, str]) -> Literal["none", "relative", "some"] | None:
    value = said.get("font-size")
    if value is None:
        if "font" not in said:
            return None
        return "none" if re.match(r"\D*0(\.0*)?(px|pt|em|rem|%)?/", said["font"]) else "some"
    size = number(value)
    if size is None:
        return "some"
    amount, unit = size
    if unit in ("em", "%"):
        return "none" if amount == 0 else "relative"
    return "none" if amount < (UNREADABLE if unit in ("", "px", "pt") else 0.05) else "some"


def color_of(color: str | None) -> Literal["white", "clear", "other"] | None:
    if color is None or color in ("inherit", ""):
        return None
    if is_clear(color):
        return "clear"
    return "white" if is_light(color) else "other"


def background_of(said: dict[str, str]) -> bool | None:
    value = said.get("background-color", said.get("background"))
    if value is None or value in ("none", "inherit", "initial", "") or is_clear(value):
        return None
    return not is_light(value)


def bold_of(said: dict[str, str]) -> bool | None:
    weight = said.get("font-weight", "")
    if weight in ("bold", "bolder") or re.fullmatch(r"[6-9]00", weight):
        return True
    if "underline" in said.get("text-decoration", "") + said.get("text-decoration-line", ""):
        return True
    if "bold" in said.get("font", ""):
        return True
    return False if weight else None


def is_raised(said: dict[str, str]) -> bool:
    if said.get("vertical-align") in ("super", "text-top"):
        return True
    top = number(said.get("top", ""))
    return said.get("position") == "relative" and top is not None and top[0] < 0


def line_of(said: dict[str, str]) -> Line | None:
    place, top = said.get("position", ""), number(said.get("top", ""))
    if top is None or not (place in ("absolute", "fixed") or place.startswith("var(")):
        return None
    height = number(said.get("line-height", ""))
    return Line(top[0], height[0] if height and height[1] in ("pt", "px") else 12)


def breaks(said: dict[str, str], where: str) -> bool:
    value = said.get(f"page-break-{where}") or said.get(f"break-{where}")
    return value in ("always", "page", "left", "right")


def rules_of(css: str) -> dict[str, str]:
    """The simple rules of a style block: for a tag, a class, a name, an attribute, or a tag with
    one of those, also inside another one (".menu .item").

    Longer ones, and those for paper or for some sizes of a screen, are left out.
    """
    css = re.sub(r"/\*.*?(\*/|\Z)", "", css, flags=re.DOTALL)
    rules: dict[str, str] = {}
    at = 0
    while (begins := css.find("{", at)) >= 0 and len(rules) < MANY_RULES:
        names = css[at:begins].rpartition(";")[2].strip("} \t\r\n").lower()
        if (media := SCREEN.fullmatch(names)) and int(media[6] or 0) <= WIDE:
            at = begins + 1  # its rules hold for the reader's screen
            continue
        if names.startswith("@"):
            depth, at = 1, begins + 1
            while depth and (found := re.compile(r"[{}]").search(css, at)):
                depth += 1 if found[0] == "{" else -1
                at = found.end()
            if depth:
                break
            continue
        ends = css.find("}", begins)
        if ends < 0:
            break
        for name in names.split(",")[:100]:
            name = " ".join(name.split())
            if name and len(name.split()) <= 2 and all(map(SELECTOR.fullmatch, name.split())):
                rules[name] = f"{rules.get(name, '')};{css[begins + 1 : ends]}"[-2000:]
        at = ends + 1
    return rules


def names_of(tag: str, given: dict[str, str]) -> list[str]:
    """The names by which a rule can mean an element, the strongest last."""
    names = [f"[{name}]" for name in given if name not in ("class", "id", "style")][:20]
    names += [f".{name}" for name in given.get("class", "").lower().split()[:20]]
    if place := given.get("id", "").lower():
        names.append(f"#{place}")
    return [tag, *(one for name in names for one in (name, tag + name))]


def weight(name: str) -> tuple[int, int]:
    """A rule for "#a" counts more than any for ".a", and that more than any for "p"."""
    return name.count("#"), name.count(".") + name.count("[")


class Rules:
    """All rules that the page has given so far."""

    def __init__(self) -> None:
        self.plain: dict[str, str] = {}
        self.inside: dict[str, list[tuple[str, str]]] = {}  # for each name: inside what, and what
        self.outer: set[str] = set()

    def add(self, css: str) -> None:
        for name, said in rules_of(css).items():
            outer, _, inner = name.rpartition(" ")
            if not outer:
                self.plain[inner] = said
            elif len(found := self.inside.setdefault(inner, [])) < 100:
                found.append((outer, said))
                self.outer.add(outer)

    def on(self, names: list[str], around: frozenset[str], own: str) -> str:
        """All that is said about an element, the strongest last."""
        found = [(weight(name), self.plain[name]) for name in names if name in self.plain]
        for name in names if self.inside else ():
            found += [
                (weight(outer + name), said)
                for outer, said in self.inside.get(name, ())
                if outer in around
            ]
        found.sort(key=lambda one: one[0])
        return ";".join([*(said for _, said in found), own])
