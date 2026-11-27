"""Unit tests for Markdown → CV model parsing."""

from __future__ import annotations

import pytest

from mdcv2pdf.model import Bullets, Entry, KeyValues, Paragraph, Tags, plain
from mdcv2pdf.parser import normalise_dates, parse

from .conftest import FIXTURES


@pytest.fixture(scope="module")
def sample():
    return parse((FIXTURES / "sample_cv.md").read_text(encoding="utf-8"))


def section(cv, title):
    return next(s for s in cv.sections if s.title == title)


def entries(sec):
    return [b for b in sec.blocks if isinstance(b, Entry)]


def test_header(sample):
    assert sample.name == "Alex Example"
    assert sample.headline == "Staff Platform Engineer"
    assert [plain(c) for c in sample.contact] == [
        "alex@example.com",
        "+1 (555) 010-0199",
        "Zürich, Switzerland",
        "github.com/alex-example",
    ]
    assert 'href="https://github.com/alex-example"' in sample.contact[-1]


def test_sections_in_source_order(sample):
    assert [s.title for s in sample.sections] == ["Profile", "Work History", "Education", "Publications", "Skills"]


def test_special_characters_are_escaped_not_dropped(sample):
    para = section(sample, "Profile").blocks[0]
    assert isinstance(para, Paragraph)
    assert "C# &amp; F#" in para.markup
    assert "&lt;angle-bracket&gt;" in para.markup
    assert "C++, C# & F#, and writing <angle-bracket> docs" in plain(para.markup)


def test_entry_heading_meta_and_description(sample):
    e = entries(section(sample, "Work History"))[0]
    assert plain(e.title) == "Staff Engineer"
    assert plain(e.org) == "Example Corp | Infrastructure"
    assert e.dates == "Mar 2022 – Present"
    assert e.location == "Remote"
    assert plain(e.description) == "Cloud provider for small businesses."


def test_tech_bullet_becomes_tags(sample):
    e = entries(section(sample, "Work History"))[0]
    bullets, tags = e.blocks
    assert isinstance(bullets, Bullets) and len(bullets.items) == 2
    assert isinstance(tags, Tags)
    assert tags.tags == ["Go", "Rust", "Kubernetes", "Terraform"]


def test_positions_within_one_company(sample):
    e = entries(section(sample, "Work History"))[1]
    assert plain(e.title) == "Sample Startup" and e.org == ""
    assert [p.title for p in e.positions] == ["Senior Engineer", "Engineer"]
    # Hyphen normalised to an en dash.
    assert e.positions[0].dates == "2019 – Feb 2022"
    # Overall range and shared location are computed from the positions.
    assert e.dates == "Jun 2017 – Feb 2022"
    assert e.location == "Berlin, Germany"
    assert all(p.location == "" for p in e.positions)
    assert isinstance(e.positions[1].blocks[-1], Tags)


def test_compact_entries_education(sample):
    edu = entries(section(sample, "Education"))
    assert [(plain(e.title), plain(e.org), e.dates) for e in edu] == [
        ("PhD Computer Science", "ETH Zürich", "2017"),
        ("BSc Mathematics (First)", "University of Example", "2012"),
    ]


def test_compact_entry_with_year_in_brackets(sample):
    (pub,) = entries(section(sample, "Publications"))
    assert plain(pub.title) == "Fast Things, Slowly"
    assert plain(pub.org) == "Journal of Examples"
    assert pub.dates == "2016"
    assert isinstance(pub.blocks[0], Bullets)
    assert 'href="https://example.com/paper"' in pub.blocks[0].items[0]


def test_skills_become_key_values(sample):
    (kv,) = section(sample, "Skills").blocks
    assert isinstance(kv, KeyValues)
    assert [(k, plain(v)) for k, v in kv.rows] == [
        ("Languages", "Go, Rust, Python, C++"),
        ("Infra", "Kubernetes, Terraform, AWS"),
    ]


def test_unclosed_italic_description_is_tolerated():
    cv = parse("# A\n\n## Experience\n\n### Dev — Co\n*Studio that ships things.\n\n*2020 – 2021* · London\n")
    (e,) = cv.sections[0].blocks
    assert plain(e.description) == "Studio that ships things."
    assert e.dates == "2020 – 2021"
    assert e.location == "London"


def test_bold_lead_bullets_inside_entries_stay_bullets():
    cv = parse("# A\n\n## Experience\n\n### Dev — Co\n\n- **PwC – Rooms:** built a game\n- plain\n")
    (e,) = cv.sections[0].blocks
    assert isinstance(e.blocks[0], Bullets)
    assert e.blocks[0].items[0].startswith("<b>PwC – Rooms:</b>")


def test_missing_name_is_an_error():
    with pytest.raises(ValueError):
        parse("## Summary\n\nNo name here.")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Sep 2017 - Nov 2017", "Sep 2017 – Nov 2017"),
        ("2019—2021", "2019 – 2021"),
        ("May 2024 – Dec 2025", "May 2024 – Dec 2025"),
    ],
)
def test_normalise_dates(raw, expected):
    assert normalise_dates(raw) == expected


def test_real_cv_structure(cv_path):
    cv = parse(cv_path.read_text(encoding="utf-8"))
    assert cv.name == "Tom Archer"
    assert [s.title for s in cv.sections] == [
        "Summary",
        "Experience",
        "Projects",
        "Skills",
        "Education",
        "Other Interests",
    ]
    exp = entries(section(cv, "Experience"))
    assert len(exp) == 6
    plum = exp[-1]
    assert plain(plum.title) == "Plum"
    assert plum.dates == "Sep 2017 – Apr 2020"
    assert [p.title for p in plum.positions] == ["Backend Engineer", "Junior Software Engineer", "Operations Intern"]
    assert plain(exp[3].description).startswith("Software studio")  # source is missing a closing '*'
