"""Shared test fixtures: a tiny synthetic .docx corpus (no real standards committed)."""

from pathlib import Path

import docx
import pytest


def _make_docx(path: Path, paragraphs: list[str]) -> None:
    document = docx.Document()
    for para in paragraphs:
        document.add_paragraph(para)
    document.save(str(path))


@pytest.fixture
def fixture_corpus(tmp_path: Path) -> Path:
    """Two minimal APRA-shaped standards, structured like the real corpus head."""
    corpus = tmp_path / "standards"
    corpus.mkdir()
    _make_docx(
        corpus / "F0001.docx",
        [
            "Banking (prudential standard) determination No. 1 of 2020",
            "Prudential Standard APS 110 Capital Adequacy",
            "Banking Act 1959",
            "This Prudential Standard sets out capital adequacy requirements for ADIs.",
            "An ADI must maintain a minimum capital ratio at all times.",
        ],
    )
    _make_docx(
        corpus / "F0002.docx",
        [
            "Prudential Standard CPS 220 Risk Management",
            "This Prudential Standard requires a risk management framework.",
            "The board is ultimately responsible for the risk management framework.",
        ],
    )
    return corpus
