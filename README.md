# mdcv2pdf

Turn a Markdown CV into a clean, ATS-friendly PDF.

```sh
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/mdcv2pdf CV.md     # → output/CV.pdf
.venv/bin/mdcv2pdf CV.md -o out.pdf
.venv/bin/python -m mdcv2pdf CV.md   # same thing, via python -m
.venv/bin/pytest             # tests against the sample CV
.venv/bin/pytest --cv CV.md  # …and against your own CV too
```

By default the PDF is written to `output/` in the directory you run the command from (created if needed). Use `-o` to choose another path.

## Markdown conventions

| Markdown | Rendered as |
| --- | --- |
| `# Name` | Name at the top |
| `**Headline**` (first bold paragraph) | Headline under the name |
| `a@b.com · +44 … · [site](https://…)` | Contact lines. Email, phone and location go on line 1; web links go on line 2 |
| `## Section` | Section heading (`---` rules are ignored) |
| `### Role — Company` | Entry heading (`—` or `\|` separates role and company) |
| `*One-line description.*` | Grey italic line under the entry heading |
| `*May 2024 – Dec 2025* · Location` | Dates and location, right-aligned on the heading line |
| `*Role · Nov 2019 – Apr 2020* · Location` | A role within the entry, e.g. promotions at one company. The company's overall date range is worked out from its roles |
| `- **Tech:** A, B, C` (also `Stack:`, `Tools:`) | Row of skill tags |
| `**Title (2019) — Org**` or `**Degree** — Uni, 2019` | Compact entry with the year right-aligned (projects, education) |
| A section that is only `- **Label:** values` bullets | Label/value table (skills) |

Dates such as `Sep 2017 - Nov 2017` are normalised to an en dash.

## What makes it ATS-friendly

- Embedded TrueType fonts with Unicode maps, so every character extracts correctly (`+`, `–`, `(`, `#`, `&`). No ligatures.
- Single column, with the text in reading order. The gap before right-aligned dates (and between tags, and between skill labels and their values) is filled with real spaces. Extractors then read `Role — Company   May 2024 – Dec 2025` as one line, not as a separate block of floating dates.
- Section headings use standard names and no letter-spacing (which extracts as `S U M M A R Y`).
- No images, headers, footers or white text. Body text is at least 7.5pt.
- Metadata (title, author, subject, skill keywords, language) and a bookmark per section.

`tests/test_ats.py` checks all of this. It extracts the text with two independent libraries (pdfminer.six and pypdf) and asserts that every word of the Markdown is present, in order, and correctly encoded.

Fonts: [Inter](https://github.com/rsms/inter), SIL Open Font License (`src/mdcv2pdf/fonts/OFL.txt`).
