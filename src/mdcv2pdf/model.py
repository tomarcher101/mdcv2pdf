"""Data model for a parsed CV.

Inline text is held as ReportLab paragraph markup (a small HTML subset:
``<b>``, ``<i>``, ``<a href>``, with ``&``, ``<`` and ``>`` escaped).
Use :func:`plain` to get the visible text back out.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Union

_TAG = re.compile(r"<[^>]+>")


def plain(markup: str) -> str:
    """Visible text of a markup string."""
    text = _TAG.sub("", markup.replace("<br/>", " "))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


@dataclass
class Paragraph:
    markup: str


@dataclass
class Bullets:
    items: list[str]


@dataclass
class Tags:
    tags: list[str]


@dataclass
class KeyValues:
    rows: list[tuple[str, str]]  # (label text, value markup)


@dataclass
class Position:
    """A role inside an entry, e.g. a promotion within one company."""

    title: str
    dates: str = ""
    location: str = ""
    blocks: list[Block] = field(default_factory=list)


@dataclass
class Entry:
    title: str  # markup
    org: str = ""  # markup
    dates: str = ""
    location: str = ""
    description: str = ""  # markup
    blocks: list[Block] = field(default_factory=list)
    positions: list[Position] = field(default_factory=list)
    # Compact entries (projects, education) show their dates straight after
    # the title instead of right-aligned.
    compact: bool = False


Block = Union[Paragraph, Bullets, Tags, KeyValues, Entry]


@dataclass
class Section:
    title: str
    blocks: list[Block] = field(default_factory=list)


@dataclass
class CV:
    name: str
    headline: str = ""
    contact: list[str] = field(default_factory=list)  # markup per item
    sections: list[Section] = field(default_factory=list)
