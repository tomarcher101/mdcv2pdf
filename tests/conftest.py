from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import pytest
from pdfminer.high_level import extract_pages, extract_text
from pdfminer.layout import LTChar, LTTextContainer, LTTextLine
from pypdf import PdfReader

from mdcv2pdf import model
from mdcv2pdf.cli import convert
from mdcv2pdf.parser import parse

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_CV = FIXTURES / "sample_cv.md"


def pytest_configure(config):
    cv = config.getoption("--cv")
    if cv is not None and not cv.is_file():
        raise pytest.UsageError(f"--cv: {cv} not found")


def pytest_generate_tests(metafunc):
    if "rendered" in metafunc.fixturenames:
        cv = metafunc.config.getoption("--cv")
        sources = [p for p in (cv, SAMPLE_CV) if p is not None]
        metafunc.parametrize("rendered", sources, ids=[p.name for p in sources], indirect=True, scope="session")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class RenderedCV:
    source: Path
    pdf: Path

    @cached_property
    def markdown(self) -> str:
        return self.source.read_text(encoding="utf-8")

    @cached_property
    def cv(self) -> model.CV:
        return parse(self.markdown)

    @cached_property
    def pdfminer_text(self) -> str:
        return extract_text(str(self.pdf))

    @cached_property
    def pypdf_text(self) -> str:
        return "\n".join(p.extract_text() or "" for p in self.reader.pages)

    @cached_property
    def reader(self) -> PdfReader:
        return PdfReader(str(self.pdf))

    @cached_property
    def lines(self) -> list[str]:
        """Text lines as pdfminer's layout analysis groups them."""
        out = []
        for page in extract_pages(str(self.pdf)):
            for box in page:
                if isinstance(box, LTTextContainer):
                    for line in box:
                        if isinstance(line, LTTextLine):
                            out.append(norm(line.get_text()))
        return [line for line in out if line]

    @cached_property
    def chars(self) -> list[LTChar]:
        out = []

        def walk(obj):
            if isinstance(obj, LTChar):
                out.append(obj)
            elif hasattr(obj, "__iter__"):
                for child in obj:
                    walk(child)

        for page in extract_pages(str(self.pdf)):
            walk(page)
        return out


@pytest.fixture(scope="session")
def cv_path(pytestconfig) -> Path:
    cv = pytestconfig.getoption("--cv")
    if cv is None:
        pytest.skip("no --cv given")
    return cv


@pytest.fixture(scope="session")
def rendered(request, tmp_path_factory) -> RenderedCV:
    source: Path = request.param
    out = tmp_path_factory.mktemp("pdf") / f"{source.stem}.pdf"
    convert(source, out)
    return RenderedCV(source, out)


@pytest.fixture(scope="session")
def real_cv(cv_path: Path, tmp_path_factory) -> RenderedCV:
    out = tmp_path_factory.mktemp("pdf") / "real.pdf"
    convert(cv_path, out)
    return RenderedCV(cv_path, out)
