"""Extraction: .docx text + standard-id/title parsing."""

from pathlib import Path

from app.ingestion.extract import extract_standard_id_title, load_docx_text


def test_load_docx_text_returns_paragraphs(fixture_corpus: Path) -> None:
    text = load_docx_text(fixture_corpus / "F0001.docx")
    assert "capital adequacy requirements for ADIs" in text
    assert "minimum capital ratio" in text


def test_extract_standard_id_and_title() -> None:
    text = "Some determination\nPrudential Standard APS 110 Capital Adequacy\nBanking Act 1959"
    standard_id, title = extract_standard_id_title(text)
    assert standard_id == "APS 110"
    assert title == "Capital Adequacy"


def test_extract_handles_cps_prefix() -> None:
    standard_id, title = extract_standard_id_title("Prudential Standard CPS 220 Risk Management")
    assert standard_id == "CPS 220"
    assert title == "Risk Management"


def test_extract_returns_none_when_absent() -> None:
    assert extract_standard_id_title("Just some text with no standard header") == (None, None)
