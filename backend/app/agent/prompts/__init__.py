"""Versioned prompt loader — prompts live as files in the repo (CLAUDE.md §18, §7), the
source of truth, never inline strings and never managed outside the code."""

from pathlib import Path

_DIR = Path(__file__).parent

# Substituted into prompts at {{corpus}}: the generated corpus inventory
# (scripts/corpus-manifest.py), so capability answers describe what the index actually
# holds instead of the model's idea of APRA's catalogue.
_CORPUS_PLACEHOLDER = "{{corpus}}"


def _corpus() -> str:
    text = (_DIR / "corpus.md").read_text(encoding="utf-8")
    # Drop the generator comment header; the model only needs the list.
    return "\n".join(
        line for line in text.splitlines() if not line.startswith("<!--") and "-->" not in line
    ).strip()


def load(name: str) -> str:
    text = (_DIR / f"{name}.md").read_text(encoding="utf-8")
    if _CORPUS_PLACEHOLDER in text:
        text = text.replace(_CORPUS_PLACEHOLDER, _corpus())
    return text
