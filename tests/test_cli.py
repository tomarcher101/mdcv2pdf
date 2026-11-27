from __future__ import annotations

import shutil
from pathlib import Path

from mdcv2pdf.cli import main

from .conftest import FIXTURES


def test_writes_pdf_to_output_folder_by_default(tmp_path, monkeypatch, capsys):
    src = tmp_path / "docs" / "cv.md"
    src.parent.mkdir()
    shutil.copy(FIXTURES / "sample_cv.md", src)
    monkeypatch.chdir(tmp_path)
    assert main([str(src)]) == 0
    out = Path("output") / "cv.pdf"
    assert out.read_bytes().startswith(b"%PDF-")
    assert str(out) in capsys.readouterr().out


def test_output_flag(tmp_path):
    out = tmp_path / "nested" / "x.pdf"
    assert main([str(FIXTURES / "sample_cv.md"), "-o", str(out)]) == 0
    assert out.exists()


def test_invalid_markdown_reports_error(tmp_path, capsys):
    src = tmp_path / "bad.md"
    src.write_text("no heading here\n")
    assert main([str(src), "-o", str(tmp_path / "bad.pdf")]) == 1
    assert "Name" in capsys.readouterr().err
