## Step
<!-- Which PLAN.md step does this PR implement? e.g. "Step 1 — Terraform remote-state backend" -->

## What changed
<!-- Describe the decision, not just the diff (CLAUDE.md §18: conventional commits, decisions recorded). -->

## Verification — Definition of Done (PLAN.md)
<!-- A step is NOT done on "it compiles" / "the plan applied cleanly" alone. -->
- [ ] **Automated:** unit/integration/contract tests for this step are in this PR and pass in CI; coverage floor met
- [ ] **Real behaviour exercised** — drove the actual flow (invoke the graph, curl the endpoint, hit the live resource); evidence below
- [ ] **Negative test** where a safety/failure property exists — proved it *blocks/refuses* when it should (refusal / guardrail / quota / global cap / auth / eval gate)
- [ ] **Idempotent** where applicable — second `terraform apply` shows no drift; unchanged re-ingest is a no-op

**Evidence** (command + output, screenshot, or Langfuse trace link):
```
```

## Cost / IAM impact
<!-- Flag any new recurring cost, or IAM broader than strictly necessary (CLAUDE.md §22). "None" is a valid answer. -->

## Rollback
- **Code:** `git revert <sha>`
- **Infra (if any):**
