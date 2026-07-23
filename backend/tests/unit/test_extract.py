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


def test_extract_handles_reporting_standards() -> None:
    # 51 of the 91 corpus docs are Reporting Standards; the Prudential-only pattern left
    # them without citation metadata (found at Step 10 while building the corpus prompt).
    standard_id, title = extract_standard_id_title(
        "Determination No. 8\nReporting Standard ARS 118.0 Off-balance Sheet Business"
    )
    assert standard_id == "ARS 118.0"
    assert title == "Off-balance Sheet Business"


def test_extract_handles_letter_suffixed_reporting_ids() -> None:
    standard_id, title = extract_standard_id_title(
        "Reporting Standard ARS 731.3A International Banking Statistics – Domestic Entity"
    )
    assert standard_id == "ARS 731.3A"
    assert title == "International Banking Statistics – Domestic Entity"
