"""Smoke test — establishes the test harness before feature code lands (Steps 4-5).

Grows into real unit tests for graph nodes, quota, auth, citation, and chunking (§14).
"""

from app import __version__


def test_version_is_set() -> None:
    assert __version__ == "0.1.0"
