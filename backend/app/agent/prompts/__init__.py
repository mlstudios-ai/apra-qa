"""Versioned prompt loader — prompts live as files in the repo (CLAUDE.md §18, §7), the
source of truth, never inline strings and never managed outside the code."""

from pathlib import Path

_DIR = Path(__file__).parent


def load(name: str) -> str:
    return (_DIR / f"{name}.md").read_text(encoding="utf-8")
