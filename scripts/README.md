# scripts/

All deploy, test, ingest, and per-step **verification** scripts live here
(CLAUDE.md §18). CI workflows and the Makefile *call* these — they never inline shell.

A script is runnable **locally and in CI unchanged**, so every "Verify" step in
PLAN.md is reproducible, not manual.

Expected over the build (not all present yet):
- `bootstrap.sh` — one-time Terraform remote-state backend (derives account ID)
- `tf.sh` — `plan` / `apply` wrapper per env
- `ingest.sh` — run the ingestion pipeline into a versioned Pinecone namespace
- `eval.sh` — run the eval suite (the deploy gate)
- `smoke.sh` — post-deploy health check
- `verify-*.sh` — the per-step verification drills
