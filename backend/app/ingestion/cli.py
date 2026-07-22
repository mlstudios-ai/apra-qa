"""Ingestion CLI — the standalone entrypoint for running and checking ingestion locally.

python -m app.ingestion.cli ingest [--namespace v1] [--force] [--dry-run]
python -m app.ingestion.cli search "capital adequacy for ADIs" [--top-k 12]
"""

import argparse
import sys

from app.core.config import get_settings
from app.ingestion import pipeline


def _cmd_ingest(args: argparse.Namespace) -> int:  # pragma: no cover - real I/O entrypoint
    settings = get_settings()
    deps = pipeline.build_deps(settings)
    stats = pipeline.run_ingestion(
        settings, deps, namespace=args.namespace, force=args.force, dry_run=args.dry_run
    )
    print(
        f"docs={stats.docs} ingested={stats.ingested} skipped={stats.skipped} "
        f"chunks={stats.chunks} namespace={args.namespace or settings.pinecone_namespace}"
        + (" [DRY RUN]" if args.dry_run else "")
    )
    return 0


def _cmd_search(args: argparse.Namespace) -> int:  # pragma: no cover - real I/O entrypoint
    settings = get_settings()
    deps = pipeline.build_deps(settings)
    results = pipeline.search(settings, deps, args.query, args.top_k, namespace=args.namespace)
    print(f"query: {args.query!r}  (top {args.top_k})")
    for i, r in enumerate(results, 1):
        cite = f"{r['standard_id'] or r['doc_id']} #{r['chunk_index']}"
        print(f"  {i:2d}. [{r['score']:.3f}] {cite} — {r['title'] or ''}")
        print(f"       {r['text'][:140].replace(chr(10), ' ')}...")
    return 0


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - arg wiring
    parser = argparse.ArgumentParser(prog="app.ingestion.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Ingest the corpus into Pinecone")
    p_ingest.add_argument("--namespace", default=None)
    p_ingest.add_argument("--force", action="store_true", help="Re-ingest even if unchanged")
    p_ingest.add_argument("--dry-run", action="store_true", help="Chunk + embed, no upsert")
    p_ingest.set_defaults(func=_cmd_ingest)

    p_search = sub.add_parser("search", help="Retrieval-quality check")
    p_search.add_argument("query")
    p_search.add_argument("--namespace", default=None)
    p_search.add_argument("--top-k", type=int, default=12)
    p_search.set_defaults(func=_cmd_search)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
