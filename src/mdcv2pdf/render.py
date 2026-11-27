"""Render a :class:`~mdcv2pdf.model.CV` to PDF with ReportLab.

ATS-related choices:

* Embedded TrueType fonts (Inter) with ToUnicode maps, so every glyph
  extracts back to the right character (``+``, ``–``, ``(`` and so on).
* One column, top-to-bottom reading order. Dates sit on the same line as
  the role they belong to.
* Section headings are real words in standard names; no letter-spacing,
  which text extractors read as ``S U M M A R Y``.
* No text in images, headers or footers; links keep their visible text.
* Document metadata (title, author, subject, keywords, language) and a
  bookmark outline of sections.
"""

from __future__ import annotations

import re
from importlib.resources import files
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
    Spacer,
)

from . import model
from .model import CV, plain

NAVY = colors.HexColor("#14213D")
ACCENT = colors.HexColor("#2B4C8C")
TEXT = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#5B6475")
PILL = colors.HexColor("#E6ECF5")

FONT = "Inter"
FONT_BOLD = "Inter-SemiBold"
FONT_HEAVY = "Inter-Bold"
FONT_ITALIC = "Inter-Italic"

PAGE = A4
MARGIN_X = 18 * mm
MARGIN_Y = 13 * mm


def register_fonts() -> None:
    if FONT in pdfmetrics.getRegisteredFontNames():
        return
    font_dir = files("mdcv2pdf") / "fonts"
    for name, file in [
        (FONT, "Inter-Regular.ttf"),
        (FONT_ITALIC, "Inter-Italic.ttf"),
        (FONT_BOLD, "Inter-SemiBold.ttf"),
        ("Inter-SemiBoldItalic", "Inter-SemiBoldItalic.ttf"),
        (FONT_HEAVY, "Inter-Bold.ttf"),
    ]:
        pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
    pdfmetrics.registerFontFamily(
        FONT, normal=FONT, bold=FONT_BOLD, italic=FONT_ITALIC, boldItalic="Inter-SemiBoldItalic"
    )


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("body", fontName=FONT, fontSize=9.6, leading=13.2, textColor=TEXT)
    s = {"body": base}
    s["name"] = ParagraphStyle("name", base, fontName=FONT_HEAVY, fontSize=27, leading=31, textColor=NAVY)
    s["headline"] = ParagraphStyle("headline", base, fontSize=12.5, leading=17, textColor=ACCENT)
    s["contact"] = ParagraphStyle("contact", base, fontSize=8.8, leading=13, textColor=MUTED)
    s["entry"] = ParagraphStyle("entry", base, fontSize=10.2, leading=13.5, textColor=NAVY)
    s["position"] = ParagraphStyle("position", base, fontName=FONT_BOLD, fontSize=9.4, leading=13, textColor=ACCENT)
    s["dates"] = ParagraphStyle("dates", base, fontSize=8.8, leading=13.5, textColor=ACCENT)
    s["desc"] = ParagraphStyle("desc", base, fontName=FONT_ITALIC, fontSize=8.8, leading=12.5, textColor=MUTED)
    s["bullet"] = ParagraphStyle("bullet", base, spaceAfter=0.8)
    s["label"] = ParagraphStyle("label", base, fontName=FONT_BOLD, textColor=NAVY)
    return s


# --------------------------------------------------------------------------
# Custom flowables


class SectionHeading(Flowable):
    """Upper-case heading with a rule beneath; adds a PDF bookmark."""

    def __init__(self, title: str, width: float):
        super().__init__()
        self.title = title
        self.width = width
        self.height = 20

    def wrap(self, availWidth, availHeight):
        self.width = availWidth
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFont(FONT_HEAVY, 9.6)
        c.setFillColor(NAVY)
        c.drawString(0, 7, self.title.upper())
        c.setStrokeColor(NAVY)
        c.setLineWidth(1)
        c.line(0, 1, self.width, 1)
        key = f"section-{id(self)}"
        c.bookmarkPage(key)
        c.addOutlineEntry(self.title, key, level=0)


class TagRow(Flowable):
    """Skill tags drawn as rounded pills, wrapping onto new rows."""

    font_size = 7.8
    pad_x = 5.5
    gap = 4
    row_h = 13
    row_gap = 3

    def __init__(self, tags: list[str]):
        super().__init__()
        self.tags = tags
        self._rows: list[list[tuple[str, float]]] = []

    def wrap(self, availWidth, availHeight):
        rows: list[list[tuple[str, float]]] = [[]]
        x = 0.0
        for tag in self.tags:
            w = stringWidth(tag, FONT, self.font_size) + 2 * self.pad_x
            if rows[-1] and x + w > availWidth:
                rows.append([])
                x = 0.0
            rows[-1].append((tag, w))
            x += w + self.gap
        self._rows = rows
        self.width = availWidth
        self.height = len(rows) * self.row_h + (len(rows) - 1) * self.row_gap
        return self.width, self.height

    def draw(self):
        c = self.canv
        y = self.height - self.row_h
        space_w = stringWidth(" ", FONT, self.font_size)
        for row in self._rows:
            x = 0.0
            c.setFillColor(PILL)
            for _, w in row:
                c.roundRect(x, y, w, self.row_h, self.row_h / 2, stroke=0, fill=1)
                x += w + self.gap
            # Text, with the gaps between pills filled by spaces so extractors
            # read the row as "TypeScript   React   Next.js" on one line.
            c.setFillColor(TEXT)
            c.setFont(FONT, self.font_size)
            x = 0.0
            for idx, (tag, w) in enumerate(row):
                c.drawString(x + self.pad_x, y + 3.9, tag)
                if idx < len(row) - 1:
                    text_end = x + w - self.pad_x
                    n = max(1, int((2 * self.pad_x + self.gap) / space_w))
                    c.drawString(text_end, y + 3.9, " " * n)
                x += w + self.gap
            y -= self.row_h + self.row_gap


class HeadingRow(Flowable):
    """A heading with right-aligned text (dates) on the same baseline.

    The gap between the two is filled with real space characters, so text
    extractors read ``Role — Company    May 2024 – Dec 2025`` as one line
    instead of floating the dates into a separate text block.
    """

    gutter = 10

    def __init__(self, left: Paragraph, right: str, right_style: ParagraphStyle):
        super().__init__()
        self.left = left
        self.right = right
        self.rs = right_style

    def _right_width(self) -> float:
        return stringWidth(self.right, self.rs.fontName, self.rs.fontSize) if self.right else 0.0

    def wrap(self, availWidth, availHeight):
        self.width = availWidth
        left_w = availWidth - (self._right_width() + self.gutter if self.right else 0)
        _, h = self.left.wrap(left_w, availHeight)
        self.height = max(h, self.rs.leading)
        return self.width, self.height

    def split(self, availWidth, availHeight):
        return []

    def _last_line(self) -> tuple[float, float]:
        """(x where the last line of the left paragraph ends, its baseline)."""
        para = self.left
        lines = para.blPara.lines
        last = lines[-1]
        extra = last.extraSpace if hasattr(last, "extraSpace") else last[0]
        style = para.style
        baseline = para.height - style.fontSize - (len(lines) - 1) * style.leading
        return para.width - extra, baseline + (self.height - para.height)

    def draw(self):
        c = self.canv
        self.left.drawOn(c, 0, self.height - self.left.height)
        if not self.right:
            return
        x_end, baseline = self._last_line()
        right_w = self._right_width()
        right_x = self.width - right_w
        c.setFont(self.rs.fontName, self.rs.fontSize)
        space_w = stringWidth(" ", self.rs.fontName, self.rs.fontSize)
        n = int((right_x - x_end) / space_w) - 1
        # Spaces have no ink, so they're drawn in the normal text colour:
        # no white or hidden text that an ATS could flag.
        c.setFillColor(self.rs.textColor)
        if n > 0:
            c.drawString(right_x - n * space_w, baseline, " " * n)
        c.drawString(right_x, baseline, self.right)


class KeyValueRow(Flowable):
    """``Label    value`` with the value in a column; spaces fill the gap so
    the label and its value extract as one line."""

    def __init__(self, label: str, value: Paragraph, label_w: float, label_style: ParagraphStyle):
        super().__init__()
        self.label = label
        self.value = value
        self.label_w = label_w
        self.ls = label_style
        self.pad = 3

    def wrap(self, availWidth, availHeight):
        self.width = availWidth
        _, h = self.value.wrap(availWidth - self.label_w, availHeight)
        self.height = h + self.pad
        return self.width, self.height

    def split(self, availWidth, availHeight):
        return []

    def draw(self):
        c = self.canv
        top = self.height - self.pad / 2
        baseline = top - self.value.style.fontSize
        c.setFont(self.ls.fontName, self.ls.fontSize)
        c.setFillColor(self.ls.textColor)
        c.drawString(0, baseline, self.label)
        end = stringWidth(self.label, self.ls.fontName, self.ls.fontSize)
        space_w = stringWidth(" ", self.ls.fontName, self.ls.fontSize)
        n = int((self.label_w - end) / space_w) - 1
        if n > 0:
            c.drawString(end, baseline, " " * n)
        # Drawn after the label: extractors group characters in stream order.
        self.value.drawOn(c, self.label_w, top - self.value.height)


# --------------------------------------------------------------------------
# Building blocks


class Builder:
    def __init__(self, width: float):
        self.width = width
        self.s = _styles()

    def header(self, cv: CV) -> list[Flowable]:
        sep = f' <font color="{ACCENT.hexval().replace("0x", "#")}">•</font> '
        muted = MUTED.hexval().replace("0x", "#")
        contact = [re.sub(r'color="[^"]*"', f'color="{muted}"', c) for c in cv.contact]
        web = [c for c in contact if "<a " in c and "mailto:" not in c and "tel:" not in c]
        plain_items = [c for c in contact if c not in web]
        link_items = web
        rows = [[Paragraph(cv.name, self.s["name"])]]
        if cv.headline:
            rows.append([Paragraph(cv.headline, self.s["headline"])])
        for items in (plain_items, link_items):
            if items:
                rows.append([Paragraph(sep.join(items), self.s["contact"])])
        t = Table(rows, colWidths=[self.width])
        t.setStyle(
            TableStyle(
                [
                    ("LINEBEFORE", (0, 0), (0, -1), 3.5, NAVY),
                    # Tables default to Helvetica, which would be added to the page unembedded.
                    ("FONTNAME", (0, 0), (-1, -1), FONT),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (0, 0), 6),
                    ("BOTTOMPADDING", (0, 1), (0, 1), 4),
                ]
            )
        )
        return [t, Spacer(1, 8)]

    def heading_row(self, left: str, right: str, style: ParagraphStyle) -> Flowable:
        return HeadingRow(Paragraph(left, style), right, self.s["dates"])

    def blocks(self, blocks: list[model.Block]) -> list[Flowable]:
        out: list[Flowable] = []
        for i, b in enumerate(blocks):
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            if isinstance(b, model.Paragraph):
                out += [Paragraph(b.markup, self.s["body"]), Spacer(1, 3)]
            elif isinstance(b, model.Bullets) and isinstance(nxt, model.Tags):
                # Keep the tag row on the same page as the last bullet.
                if len(b.items) > 1:
                    out.append(self.bullets(b.items[:-1]))
                out.append(KeepTogether([self.bullets(b.items[-1:]), Spacer(1, 2), TagRow(nxt.tags), Spacer(1, 2)]))
            elif isinstance(b, model.Bullets):
                out.append(self.bullets(b.items))
            elif isinstance(b, model.Tags):
                if not isinstance(blocks[i - 1] if i else None, model.Bullets):
                    out += [Spacer(1, 2), TagRow(b.tags), Spacer(1, 2)]
            elif isinstance(b, model.KeyValues):
                out += self.key_values(b)
            elif isinstance(b, model.Entry):
                out += self.entry(b)
        return out

    def bullets(self, items: list[str]) -> ListFlowable:
        return ListFlowable(
            [ListItem(Paragraph(i, self.s["bullet"]), leftIndent=12) for i in items],
            bulletType="bullet",
            start="•",
            bulletFontName=FONT,
            bulletFontSize=8,
            bulletColor=ACCENT,
            bulletOffsetY=-0.5,
            leftIndent=12,
            spaceBefore=1,
        )

    def key_values(self, kv: model.KeyValues) -> list[Flowable]:
        style = self.s["label"]
        label_w = max(stringWidth(label, style.fontName, style.fontSize) for label, _ in kv.rows) + 12
        return [KeyValueRow(label, Paragraph(v, self.s["body"]), label_w, style) for label, v in kv.rows]

    def entry(self, e: model.Entry) -> list[Flowable]:
        title = e.title + (f" — {e.org}" if e.org else "")
        right = " · ".join(p for p in (e.dates, e.location) if p)
        if e.compact and right:
            accent = ACCENT.hexval().replace("0x", "#")
            title += f' <font color="{accent}">· {model_escape(right)}</font>'
            right = ""
        head: list[Flowable] = [self.heading_row(title, right, self.s["entry"])]
        if e.description:
            head += [Spacer(1, 1), Paragraph(e.description, self.s["desc"])]
        body = self.blocks(e.blocks)
        for p in e.positions:
            pos_right = " · ".join(x for x in (p.dates, p.location) if x)
            pos_head = [Spacer(1, 5), self.heading_row(model_escape(p.title), pos_right, self.s["position"])]
            pos_body = self.blocks(p.blocks)
            body += _keep_with_first(pos_head, pos_body)
        compact = not body
        out = _keep_with_first(head, body)
        out.append(Spacer(1, 2 if compact else 7))
        return out

    def section(self, section: model.Section) -> list[Flowable]:
        heading = [Spacer(1, 4), SectionHeading(section.title, self.width), Spacer(1, 6)]
        body = self.blocks(section.blocks)
        # Even out the gap before the next section, whatever this one ends with.
        tail = body[-1].height if body and isinstance(body[-1], Spacer) else 0
        if tail < 7:
            body.append(Spacer(1, 7 - tail))
        return _keep_with_first(heading, body)


def _keep_with_first(head: list[Flowable], body: list[Flowable]) -> list[Flowable]:
    """Keep a heading on the same page as the first thing beneath it.

    Nested KeepTogethers mis-measure in ReportLab, so an inner group is
    unwrapped before being merged with the heading.
    """
    if not body:
        return [KeepTogether(head)]
    first = body[0]
    inner = list(first._content) if isinstance(first, KeepTogether) else [first]  # noqa: SLF001
    return [KeepTogether(head + inner)] + body[1:]


def model_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def keywords(cv: CV) -> list[str]:
    seen: dict[str, None] = {}

    def walk(blocks):
        for b in blocks:
            if isinstance(b, model.Tags):
                seen.update(dict.fromkeys(b.tags))
            elif isinstance(b, model.KeyValues):
                for _, v in b.rows:
                    seen.update(dict.fromkeys(x.strip() for x in plain(v).split(",") if x.strip()))
            elif isinstance(b, model.Entry):
                walk(b.blocks)
                for p in b.positions:
                    walk(p.blocks)

    for s in cv.sections:
        walk(s.blocks)
    return list(seen)


def render(cv: CV, output: str | Path, lang: str = "en-GB") -> Path:
    register_fonts()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output),
        pagesize=PAGE,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=MARGIN_Y,
        title=f"{cv.name} — CV",
        author=cv.name,
        subject=cv.headline or "Curriculum Vitae",
        keywords=keywords(cv),
        creator="mdcv2pdf",
        lang=lang,
        # Otherwise ReportLab adds an unused, unembedded Helvetica to each page.
        initialFontName=FONT,
    )
    # SimpleDocTemplate's frame has 6pt padding each side.
    b = Builder(doc.width - 12)
    story: list[Flowable] = b.header(cv)
    for section in cv.sections:
        story += b.section(section)
    doc.build(story)
    return output
