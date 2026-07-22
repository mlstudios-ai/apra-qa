# terraform/envs/prod

Prod environment root config. **Separate state from `dev`** — a prod rollback never
touches dev and vice-versa (PLAN.md).

Promoted to only after the eval gate passes in dev (CLAUDE.md §15, PLAN.md Step 12).
Lambda ships by image **digest** and the `prod` alias moves between immutable
versions, so rollback is an alias update, not a rebuild.
