"""Command-line entry point: ``mdcv2pdf CV.md [-o CV.pdf]``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .parser import parse
from .render import render

OUTPUT_DIR = Path("output")


def convert(source: str | Path, output: str | Path | None = None) -> Path:
    source = Path(source)
    output = Path(output) if output else OUTPUT_DIR / f"{source.stem}.pdf"
    return render(parse(source.read_text(encoding="utf-8")), output)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mdcv2pdf", description="Build an ATS-friendly PDF CV from Markdown.")
    ap.add_argument("source", type=Path, help="Markdown CV")
    ap.add_argument("-o", "--output", type=Path, help="PDF to write (default: output/<source name>.pdf)")
    args = ap.parse_args(argv)
    if not args.source.is_file():
        ap.error(f"{args.source} not found")
    try:
        out = convert(args.source, args.output)
    except ValueError as exc:
        print(f"mdcv2pdf: {exc}", file=sys.stderr)
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
