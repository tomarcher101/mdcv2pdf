"""Parse a Markdown CV into the :mod:`mdcv2pdf.model` structures.

Conventions understood (see README for the full list):

* ``# Name`` then a bold headline paragraph, then a contact line whose items
  are separated by `` · `` (or `` | ``).
* ``## Section`` headings. ``---`` rules are ignored.
* ``### Role — Company`` starts an entry. An italic paragraph containing a
  date range is the entry's meta line (``*May 2024 – Dec 2025* · Location``);
  any other italic paragraph is a one-line description. A meta line with a
  leading role (``*Backend Engineer · Nov 2019 – Apr 2020*``) starts a
  position within the entry.
* A bullet starting ``**Tech:**`` becomes a row of skill tags.
* A paragraph that is bold, or starts bold followed by `` — `` or ``,``,
  starts a compact entry (projects, education); a year in brackets or after
  a trailing comma is pulled out as its date.
* A section whose only content is ``- **Label:** values`` bullets becomes a
  label/value table.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from markdown_it import MarkdownIt
from markdown_it.token import Token

from .model import CV, Bullets, Entry, KeyValues, Paragraph, Position, Section, Tags, plain

LINK_COLOR = "#2B4C8C"
TAG_LABELS = {"tech", "technologies", "tech stack", "stack", "tools"}

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
_DATE = rf"(?:{_MONTH}\s+)?\d{{4}}"
_END = rf"(?:{_DATE}|Present|Current|Now|Ongoing)"
DATE_RANGE = re.compile(rf"{_DATE}(?:\s*[–—-]\s*{_END})?", re.IGNORECASE)
_DASH = re.compile(r"\s*[–—-]\s*")
_HEADING_SPLIT = re.compile(r"\s+[—|]\s+")

_md = MarkdownIt("commonmark", {"html": False, "linkify": True, "typographer": False}).enable("linkify")


# --------------------------------------------------------------------------
# Inline rendering


def render_inline(children: list[Token] | None) -> str:
    """Convert markdown-it inline tokens to ReportLab paragraph markup."""
    out: list[str] = []
    for tok in children or []:
        t = tok.type
        if t == "text":
            out.append(html.escape(tok.content, quote=False))
        elif t == "strong_open":
            out.append("<b>")
        elif t == "strong_close":
            out.append("</b>")
        elif t == "em_open":
            out.append("<i>")
        elif t == "em_close":
            out.append("</i>")
        elif t == "link_open":
            href = html.escape(tok.attrGet("href") or "", quote=True)
            out.append(f'<a href="{href}" color="{LINK_COLOR}">')
        elif t == "link_close":
            out.append("</a>")
        elif t == "code_inline":
            out.append(html.escape(tok.content, quote=False))
        elif t == "softbreak":
            out.append(" ")
        elif t == "hardbreak":
            out.append("<br/>")
        elif t == "html_inline":
            continue  # drop raw HTML
        elif tok.children:
            out.append(render_inline(tok.children))
        else:
            out.append(html.escape(tok.content, quote=False))
    return "".join(out).strip()


def markup_from_text(text: str) -> str:
    """Parse a fragment of inline markdown and return markup."""
    tokens = _md.parseInline(text)
    return render_inline(tokens[0].children if tokens else [])


def normalise_dates(text: str) -> str:
    """Use an en dash with spaces in date ranges: ``Sep 2017 - Nov 2017`` →
    ``Sep 2017 – Nov 2017``."""
    return _DASH.sub(" – ", text.strip())


# --------------------------------------------------------------------------
# Block structure


@dataclass
class _Block:
    kind: str  # "heading" | "para" | "list"
    level: int = 0
    inline: Token | None = None
    items: list[list[Token]] | None = None

    @property
    def raw(self) -> str:
        return self.inline.content.strip() if self.inline else ""

    @property
    def children(self) -> list[Token]:
        return self.inline.children or [] if self.inline else []


def _blocks(tokens: list[Token]) -> list[_Block]:
    out: list[_Block] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open":
            out.append(_Block("heading", int(tok.tag[1:]), tokens[i + 1]))
            i += 3
        elif tok.type == "paragraph_open":
            out.append(_Block("para", inline=tokens[i + 1]))
            i += 3
        elif tok.type in ("bullet_list_open", "ordered_list_open"):
            close = tok.type.replace("_open", "_close")
            depth, items, current = 0, [], None
            i += 1
            while i < len(tokens) and not (tokens[i].type == close and depth == 0):
                t = tokens[i]
                if t.type in ("bullet_list_open", "ordered_list_open"):
                    depth += 1
                elif t.type in ("bullet_list_close", "ordered_list_close"):
                    depth -= 1
                elif t.type == "list_item_open":
                    current = []
                    items.append(current)
                elif t.type == "inline" and current is not None:
                    current.append(t)
                i += 1
            out.append(_Block("list", items=items))
            i += 1
        else:
            i += 1  # hr, html blocks, etc.
    return out


def _item_markup(inlines: list[Token]) -> str:
    return " ".join(render_inline(t.children) for t in inlines)


def _item_children(inlines: list[Token]) -> list[Token]:
    out: list[Token] = []
    for t in inlines:
        out.extend(t.children or [])
    return out


def _bold_lead(children: list[Token]) -> tuple[str, list[Token]] | None:
    """If the inline content starts with bold text, return (bold text, rest)."""
    # markdown-it emits empty text tokens around emphasis; ignore them.
    children = [c for c in children if not (c.type == "text" and not c.content)]
    if not children or children[0].type != "strong_open":
        return None
    depth = 0
    for idx, tok in enumerate(children):
        if tok.type == "strong_open":
            depth += 1
        elif tok.type == "strong_close":
            depth -= 1
            if depth == 0:
                return plain(render_inline(children[1:idx])), children[idx + 1 :]
    return None


# --------------------------------------------------------------------------
# Interpretation


def _meta_line(raw: str) -> tuple[str, str, str] | None:
    """Parse ``*Role · Mon YYYY – Mon YYYY* · Location`` → (role, dates, location)."""
    if not raw.startswith("*"):
        return None
    text = raw.replace("*", "").strip()
    parts = [p.strip() for p in re.split(r"\s+[·|]\s+", text)]
    for idx, part in enumerate(parts):
        if DATE_RANGE.fullmatch(part):
            role = " · ".join(parts[:idx])
            location = " · ".join(parts[idx + 1 :])
            return role, normalise_dates(part), location
    return None


def _split_dates(text: str) -> tuple[str, str]:
    """Pull a date out of ``Name (2019)`` or ``Thing, 2019``."""
    m = re.search(rf"\s*\(({DATE_RANGE.pattern})\)", text, re.IGNORECASE)
    if m:
        return (text[: m.start()] + text[m.end() :]).strip(), normalise_dates(m.group(1))
    m = re.search(rf",\s*({DATE_RANGE.pattern})\s*$", text, re.IGNORECASE)
    if m:
        return text[: m.start()].strip(), normalise_dates(m.group(1))
    return text.strip(), ""


def _split_heading(text: str) -> tuple[str, str]:
    parts = _HEADING_SPLIT.split(text, maxsplit=1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else (text.strip(), "")


def _compact_entry(block: _Block) -> Entry | None:
    lead = _bold_lead(block.children)
    if lead is None:
        return None
    bold_text, rest = lead
    rest_text = plain(render_inline(rest))
    whole_bold = not rest_text
    if not whole_bold and not re.match(r"^[—–|,]", rest_text):
        return None
    full = bold_text if whole_bold else f"{bold_text} {rest_text}"
    full, dates = _split_dates(full)
    if whole_bold:
        title, org = _split_heading(full)
    else:
        title = bold_text
        org = re.sub(r"^[—–|,]\s*", "", full[len(bold_text) :].strip())
    esc = lambda s: html.escape(s, quote=False)  # noqa: E731
    return Entry(
        title=f"<b>{esc(title)}</b>",
        org=(f"<b>{esc(org)}</b>" if whole_bold else esc(org)) if org else "",
        dates=dates,
        compact=True,
    )


def _bullets_to_blocks(items: list[list[Token]]) -> list:
    """Split a list into ordinary bullets and tag rows."""
    out: list = []
    bullets: list[str] = []
    for inlines in items:
        children = _item_children(inlines)
        lead = _bold_lead(children)
        if lead and lead[0].rstrip(":").strip().lower() in TAG_LABELS:
            if bullets:
                out.append(Bullets(bullets))
                bullets = []
            text = plain(render_inline(lead[1])).rstrip(".")
            out.append(Tags([t.strip() for t in text.split(",") if t.strip()]))
        else:
            bullets.append(_item_markup(inlines))
    if bullets:
        out.append(Bullets(bullets))
    return out


def _key_values(items: list[list[Token]]) -> KeyValues | None:
    rows = []
    for inlines in items:
        lead = _bold_lead(_item_children(inlines))
        if not lead or not lead[0].endswith(":"):
            return None
        rows.append((lead[0].rstrip(":").strip(), render_inline(lead[1])))
    return KeyValues(rows) if rows else None


def _date_key(dates: str, end: bool) -> tuple[int, int]:
    months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    parts = [p for p in _DASH.split(dates) if p]
    if not parts:
        return (0, 0)
    part = parts[-1] if end else parts[0]
    if re.fullmatch(r"present|current|now|ongoing", part, re.IGNORECASE):
        return (9999, 12)
    m = re.match(rf"(?:({_MONTH})\s+)?(\d{{4}})", part, re.IGNORECASE)
    if not m:
        return (0, 0)
    month = months.index(m.group(1)[:3].lower()) + 1 if m.group(1) else (12 if end else 1)
    return (int(m.group(2)), month)


def _finish_entry(entry: Entry) -> None:
    """Give a multi-position entry an overall date range and location."""
    if not entry.positions:
        return
    dated = [p for p in entry.positions if p.dates]
    if not entry.dates and dated:
        first = min(dated, key=lambda p: _date_key(p.dates, end=False))
        last = max(dated, key=lambda p: _date_key(p.dates, end=True))
        start = _DASH.split(first.dates)[0]
        finish = _DASH.split(last.dates)[-1]
        entry.dates = start if start == finish else f"{start} – {finish}"
    locations = {p.location for p in entry.positions if p.location}
    if not entry.location and len(locations) == 1:
        entry.location = locations.pop()
        for p in entry.positions:
            p.location = ""


def _parse_section(title: str, blocks: list[_Block]) -> Section:
    section = Section(title=title)
    lists = [b for b in blocks if b.kind == "list"]
    if len(blocks) == 1 and lists:
        kv = _key_values(lists[0].items or [])
        if kv:
            section.blocks.append(kv)
            return section

    entry: Entry | None = None
    from_heading = False

    def target() -> list:
        if entry is None:
            return section.blocks
        if entry.positions:
            return entry.positions[-1].blocks
        return entry.blocks

    def close() -> None:
        if entry is not None:
            _finish_entry(entry)

    for b in blocks:
        if b.kind == "heading":
            close()
            t, org = _split_heading(b.raw)
            entry = Entry(
                title=f"<b>{markup_from_text(t)}</b>",
                org=f"<b>{markup_from_text(org)}</b>" if org else "",
            )
            from_heading = True
            section.blocks.append(entry)
        elif b.kind == "list":
            target().extend(_bullets_to_blocks(b.items or []))
        elif entry is not None and from_heading and (meta := _meta_line(b.raw)):
            role, dates, location = meta
            if role:
                entry.positions.append(Position(role, dates, location))
            elif not entry.dates:
                entry.dates, entry.location = dates, location
            else:
                target().append(Paragraph(markup_from_text(b.raw)))
        elif (
            entry is not None
            and from_heading
            and b.raw.startswith(("*", "_"))
            and not entry.description
            and not entry.blocks
            and not entry.positions
        ):
            # Italic one-liner. Tolerate a missing closing asterisk.
            entry.description = markup_from_text(b.raw.strip("*_ "))
        elif not from_heading and (compact := _compact_entry(b)):
            close()
            entry = compact
            section.blocks.append(entry)
        else:
            target().append(Paragraph(render_inline(b.children)))
    close()
    return section


def parse(markdown: str) -> CV:
    blocks = _blocks(_md.parse(markdown))
    cv = CV(name="")
    i = 0
    # Header: everything before the first level-2 heading.
    while i < len(blocks) and not (blocks[i].kind == "heading" and blocks[i].level <= 2 and cv.name):
        b = blocks[i]
        if b.kind == "heading" and b.level == 1 and not cv.name:
            cv.name = plain(render_inline(b.children))
        elif b.kind == "para":
            lead = _bold_lead(b.children)
            if lead and not plain(render_inline(lead[1])) and not cv.headline:
                cv.headline = lead[0]
            elif re.search(r"\s[·|]\s", b.raw) or "@" in b.raw:
                markup = render_inline(b.children)
                cv.contact.extend(p.strip() for p in re.split(r"\s+[·|]\s+", markup) if p.strip())
            elif not cv.headline:
                cv.headline = plain(render_inline(b.children))
        elif b.kind == "heading" and b.level == 2:
            break
        i += 1

    # Sections
    current_title: str | None = None
    current: list[_Block] = []
    for b in blocks[i:]:
        if b.kind == "heading" and b.level <= 2:
            if current_title is not None:
                cv.sections.append(_parse_section(current_title, current))
            current_title, current = plain(render_inline(b.children)), []
        else:
            current.append(b)
    if current_title is not None:
        cv.sections.append(_parse_section(current_title, current))
    if not cv.name:
        raise ValueError("CV must start with a '# Name' heading")
    return cv
