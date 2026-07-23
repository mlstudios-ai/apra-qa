"""Extract text and identity from a single APRA .docx standard.

.docx is used (not PDF) so heading and table structure survive extraction (CLAUDE.md §8).
Each document is handled individually — the corpus is never concatenated before chunking.
"""

import re
from pathlib import Path

import docx

# Matches e.g. "Prudential Standard APS 117 Capital Adequacy: Interest Rate Risk ..."
# and "Reporting Standard ARS 118.0 Off-balance Sheet Business". The id group covers
# APS/CPS/GPS/LPS/SPS-style ids (and OCR variants like "3PS") plus ARS decimal forms
# (118.0, 720.5, 731.3A). 51 of the 91 corpus docs are Reporting Standards — the
# original Prudential-only pattern left them without citation metadata (found at Step 10).
_STANDARD_RE = re.compile(
    r"(?:Prudential|Reporting) Standard\s+([0-9A-Z]{2,4}\s*\d{2,4}(?:\.\d[A-Z]?)?)\s+(.+)",
)


def load_docx_text(path: Path) -> str:
    """Return the document's text: paragraphs then table rows, newline-joined."""
    document = docx.Document(str(path))
    parts: list[str] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_standard_id_title(text: str) -> tuple[str | None, str | None]:
    """Best-effort standard id (e.g. "APS 117") and title from the document head.

    Returns (None, None) when no "Prudential Standard <id> <title>" line is found in the
    first lines — the chunk still ingests, just without those citation aids.
    """
    for line in text.splitlines()[:40]:
        match = _STANDARD_RE.search(line)
        if match:
            standard_id = re.sub(r"\s+", " ", match.group(1).strip())
            title = match.group(2).strip().rstrip(".")
            return standard_id, title
    return None, None
