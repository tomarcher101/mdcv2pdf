"""ATS-parseability tests for the generated PDF.

Applicant tracking systems read the PDF's text layer. These tests extract
that text with two independent libraries (pdfminer.six, which does layout
analysis, and pypdf, which reads the content stream in order) and check
that what comes out is complete, correctly encoded, in reading order, and
that the file has the structure parsers rely on.
"""

from __future__ import annotations

import html
import re
from collections import Counter

import pytest
from markdown_it import MarkdownIt
from pypdf.generic import IndirectObject

from mdcv2pdf import model
from mdcv2pdf.model import plain
from mdcv2pdf.parser import TAG_LABELS

from .conftest import RenderedCV, norm

EXTRACTORS = ["pdfminer_text", "pypdf_text"]
SEPARATORS = {"—", "–", "·", "•", "|", "-"}


def tokens(text: str) -> list[str]:
    out = []
    for raw in text.lower().split():
        tok = raw.strip(".,;:()\"'!?*")
        if tok and tok not in SEPARATORS:
            out.append(tok)
    return out


def visible_markdown_text(md: str) -> str:
    """The words a reader sees in the Markdown, minus tag labels like 'Tech:'."""
    rendered = MarkdownIt("commonmark", {"html": False, "linkify": True}).enable("linkify").render(md)
    text = html.unescape(re.sub(r"<[^>]+>", " ", rendered))
    for label in TAG_LABELS:
        text = re.sub(rf"\b{re.escape(label)}:", " ", text, flags=re.IGNORECASE)
    return text


def expected_in_order(cv: model.CV) -> list[str]:
    """Visible text of the body in the order it's laid out on the page."""
    out: list[str] = []

    def blocks(bs):
        for b in bs:
            if isinstance(b, model.Paragraph):
                out.append(plain(b.markup))
            elif isinstance(b, model.Bullets):
                out.extend(plain(i) for i in b.items)
            elif isinstance(b, model.Tags):
                out.extend(b.tags)
            elif isinstance(b, model.KeyValues):
                for k, v in b.rows:
                    out.extend([k, plain(v)])
            elif isinstance(b, model.Entry):
                out.extend([plain(b.title), plain(b.org), b.dates, b.location, plain(b.description)])
                blocks(b.blocks)
                for p in b.positions:
                    out.extend([p.title, p.dates, p.location])
                    blocks(p.blocks)

    for s in cv.sections:
        out.append(s.title)
        blocks(s.blocks)
    return [t for t in out if t]


def is_subsequence(needle: list[str], haystack: list[str]) -> tuple[bool, int]:
    it = iter(haystack)
    for i, tok in enumerate(needle):
        if not any(tok == h for h in it):
            return False, i
    return True, len(needle)


def resolve(obj):
    return obj.get_object() if isinstance(obj, IndirectObject) else obj


# --------------------------------------------------------------------------
# Text content


@pytest.mark.parametrize("extractor", EXTRACTORS)
def test_every_word_is_extractable(rendered: RenderedCV, extractor):
    extracted = Counter(tokens(getattr(rendered, extractor)))
    missing = [w for w in tokens(visible_markdown_text(rendered.markdown)) if w not in extracted]
    assert not missing, f"words missing from {extractor} text: {missing[:20]}"


@pytest.mark.parametrize("extractor", EXTRACTORS)
def test_text_is_extracted_in_reading_order(rendered: RenderedCV, extractor):
    expected = tokens(" ".join(expected_in_order(rendered.cv)))
    ok, at = is_subsequence(expected, tokens(getattr(rendered, extractor)))
    assert ok, f"{extractor}: out of order at {expected[max(0, at - 5) : at + 5]}"


@pytest.mark.parametrize("extractor", EXTRACTORS)
def test_no_garbled_glyphs(rendered: RenderedCV, extractor):
    text = getattr(rendered, extractor)
    assert "(cid:" not in text, "glyphs without a Unicode mapping"
    assert "�" not in text
    assert not re.search(r"[-]", text), "private-use characters"
    assert not re.search(r"[ﬀ-ﬆ]", text), "ligature glyphs (fi, fl, ...) confuse keyword matching"


@pytest.mark.parametrize("extractor", EXTRACTORS)
def test_punctuation_and_symbols_survive(real_cv: RenderedCV, extractor):
    text = getattr(real_cv, extractor)
    for needle in ["+44 7502 365826", "May 2024 – Dec 2025", "(Contract)", "C#", "Tools & Cloud", "7+ years'", "(2:1)"]:
        assert needle in text, f"{needle!r} not extracted intact by {extractor}"


def test_no_hyphenation_splitting_words(rendered: RenderedCV):
    # A line ending in a letter followed by '-' would mean a word was broken.
    broken = [line for line in rendered.lines if re.search(r"[a-z]-$", line)]
    assert not broken, broken


# --------------------------------------------------------------------------
# Structure an ATS relies on


def test_contact_details_at_top(rendered: RenderedCV):
    top = "\n".join(rendered.lines[:6])
    assert rendered.cv.name in rendered.lines[0]
    assert re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", top), "email not near the top"
    assert re.search(r"\+?\d[\d ()-]{7,}\d", top), "phone not near the top"


def test_section_headings_are_own_lines_and_whole_words(rendered: RenderedCV):
    for s in rendered.cv.sections:
        assert s.title.upper() in rendered.lines, f"heading {s.title!r} not on its own line"
    spaced = [line for line in rendered.lines if re.fullmatch(r"(?:\S ){3,}\S", line)]
    assert not spaced, f"letter-spaced text extracts as separate letters: {spaced}"


def test_section_headings_in_source_order(rendered: RenderedCV):
    positions = [rendered.lines.index(s.title.upper()) for s in rendered.cv.sections]
    assert positions == sorted(positions)


def test_real_cv_uses_standard_section_names(real_cv: RenderedCV):
    titles = {s.title.lower() for s in real_cv.cv.sections}
    assert {"summary", "experience", "education", "skills"} <= titles


def _all_entries(cv):
    for s in cv.sections:
        for b in s.blocks:
            if isinstance(b, model.Entry):
                yield b


def test_dates_on_same_line_as_their_role(rendered: RenderedCV):
    """Right-aligned dates must not float off into a separate text block."""
    checked = 0
    for e in _all_entries(rendered.cv):
        heads = [(plain(e.title), e.dates)] + [(p.title, p.dates) for p in e.positions]
        for title, dates in heads:
            if not dates:
                continue
            candidates = [ln for ln in rendered.lines if ln.startswith(title)]
            assert candidates, f"no line starting with {title!r}"
            assert any(dates in ln for ln in candidates), f"{dates!r} not on the same line as {title!r}: {candidates}"
            checked += 1
    assert checked


def test_compact_dates_follow_title_experience_dates_right_aligned(rendered: RenderedCV):
    """Projects/education dates sit just after the title; experience dates
    are right-aligned (a run of filler spaces before them)."""
    for e in _all_entries(rendered.cv):
        if not e.dates:
            continue
        line = next(ln for ln in rendered.lines if ln.startswith(plain(e.title)) and e.dates in ln)
        raw_gap = re.search(rf"\s{{3,}}{re.escape(e.dates)}", _raw_line(rendered, line))
        if e.compact:
            assert line.endswith(f"· {e.dates}"), line
            assert not raw_gap, f"compact entry date is right-aligned: {line!r}"
        else:
            assert raw_gap, f"experience date is not right-aligned: {line!r}"


def _raw_line(rendered: RenderedCV, normalised: str) -> str:
    """The un-normalised pdfminer text of a line (keeps runs of spaces)."""
    for raw in rendered.pdfminer_text.splitlines():
        if norm(raw) == normalised:
            return raw
    raise AssertionError(f"line not found: {normalised!r}")


def test_tags_extract_as_one_line(rendered: RenderedCV):
    for e in _all_entries(rendered.cv):
        for b in e.blocks + [blk for p in e.positions for blk in p.blocks]:
            if isinstance(b, model.Tags):
                assert any(ln.startswith(b.tags[0]) and b.tags[-1] in ln for ln in rendered.lines), b.tags


def test_skill_labels_on_same_line_as_values(rendered: RenderedCV):
    for s in rendered.cv.sections:
        for b in s.blocks:
            if isinstance(b, model.KeyValues):
                for label, value in b.rows:
                    first_word = plain(value).split()[0]
                    assert any(ln.startswith(label) and first_word in ln for ln in rendered.lines), label


# --------------------------------------------------------------------------
# PDF internals


def test_fonts_embedded_with_unicode_maps(rendered: RenderedCV):
    seen = 0
    for page in rendered.reader.pages:
        fonts = resolve(resolve(page["/Resources"]).get("/Font", {}))
        for ref in fonts.values():
            font = resolve(ref)
            seen += 1
            assert "/ToUnicode" in font, f"{font.get('/BaseFont')} has no ToUnicode map"
            desc = font.get("/FontDescriptor")
            if desc is None and "/DescendantFonts" in font:
                desc = resolve(font["/DescendantFonts"][0]).get("/FontDescriptor")
            desc = resolve(desc)
            assert desc is not None and any(k in desc for k in ("/FontFile", "/FontFile2", "/FontFile3")), (
                f"{font.get('/BaseFont')} is not embedded"
            )
    assert seen


def test_no_images(rendered: RenderedCV):
    """All content is real text; nothing is rasterised."""
    for page in rendered.reader.pages:
        xobjects = resolve(resolve(page["/Resources"]).get("/XObject", {}))
        for ref in xobjects.values():
            assert resolve(ref).get("/Subtype") != "/Image"


def test_no_hidden_or_tiny_text(rendered: RenderedCV):
    width = float(rendered.reader.pages[0].mediabox.width)
    height = float(rendered.reader.pages[0].mediabox.height)
    for ch in rendered.chars:
        if ch.get_text().isspace():
            continue
        assert ch.size >= 7.5, f"{ch.get_text()!r} at {ch.size:.1f}pt"
        colour = ch.graphicstate.ncolor
        assert colour not in ((1, 1, 1), [1, 1, 1], 1), f"white text: {ch.get_text()!r}"
        assert 0 <= ch.x0 and ch.x1 <= width and 0 <= ch.y0 and ch.y1 <= height, "text off the page"


def test_metadata(rendered: RenderedCV):
    meta = rendered.reader.metadata
    assert rendered.cv.name in meta.title
    assert meta.author == rendered.cv.name
    assert meta.subject == rendered.cv.headline
    assert resolve(rendered.reader.trailer["/Root"]).get("/Lang"), "document language not set"


def test_keywords_include_skills(real_cv: RenderedCV):
    keywords = real_cv.reader.metadata.get("/Keywords", "")
    for skill in ["TypeScript", "React Native", "Django", "AWS"]:
        assert skill in keywords


def test_outline_lists_sections(rendered: RenderedCV):
    titles = [item.title for item in rendered.reader.outline]
    assert titles == [s.title for s in rendered.cv.sections]


def test_links_are_clickable(rendered: RenderedCV):
    uris = set()
    for page in rendered.reader.pages:
        for annot in page.get("/Annots", []) or []:
            action = resolve(resolve(annot).get("/A", {}))
            if action and "/URI" in action:
                uris.add(action["/URI"])
    expected = set(re.findall(r'href="([^"]+)"', " ".join(rendered.cv.contact)))
    assert expected <= uris


def test_real_cv_fits_two_a4_pages(real_cv: RenderedCV):
    pages = real_cv.reader.pages
    assert len(pages) <= 2
    box = pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (595, 842)


def test_extractors_agree(rendered: RenderedCV):
    """Both libraries should see the same words, whatever their layout logic."""
    a = Counter(tokens(norm(rendered.pdfminer_text)))
    b = Counter(tokens(norm(rendered.pypdf_text)))
    diff = (a - b) + (b - a)
    assert sum(diff.values()) <= 3, diff.most_common(10)
