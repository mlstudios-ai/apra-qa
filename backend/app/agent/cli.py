"""Local agent runner — ask a question, print the answer, path, and citations.

python -m app.agent.cli "What are the capital adequacy requirements for ADIs?"
"""

import argparse
import sys

from langchain_core.messages import HumanMessage

from app.agent.deps import build_deps
from app.agent.graph import build_graph
from app.core.config import get_settings


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - real I/O entrypoint
    parser = argparse.ArgumentParser(prog="app.agent.cli")
    parser.add_argument("question")
    parser.add_argument("--thread", default="local")
    args = parser.parse_args(argv)

    settings = get_settings()
    graph = build_graph(build_deps(settings))
    result = graph.invoke(
        {"messages": [HumanMessage(content=args.question)]},
        config={
            "configurable": {"thread_id": args.thread},
            "recursion_limit": settings.recursion_limit,
        },
    )

    print(f"[path: {result.get('path')}]")
    print(result.get("answer", ""))
    for c in result.get("citations") or []:
        print(f"  - {c.label()}  {c.title or ''}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
