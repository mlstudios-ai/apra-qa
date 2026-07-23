"""Smoke test — establishes the test harness before feature code lands (Steps 4-5).

Grows into real unit tests for graph nodes, quota, auth, citation, and chunking (§14).
"""

from app import __version__


def test_version_is_set() -> None:
    assert __version__ == "0.1.0"


def test_agent_system_prompt_embeds_generated_corpus() -> None:
    # Capability answers must describe the ACTUAL corpus, not model knowledge: the
    # {{corpus}} placeholder is replaced by the generated inventory at load time.
    from app.agent import prompts

    text = prompts.load("agent_system")
    assert "{{corpus}}" not in text
    assert "APS 110 — Capital Adequacy" in text  # prudential standards present
    assert "ARS 118.0" in text  # reporting standards present (the Step-10 extractor fix)
