# Standard practices — building production-ready apps with coding agents

A reusable template of the standards this project is built to. It captures **how** we
work (especially *with a coding agent*), not just what we build. Copy it into a new
project and adapt. It is a **living document** — every time we agree a new standard, it
gets added here as we go, not at the end.

Each standard is stated as a rule, with the **why**, because the reasoning is what makes
it portable to the next project.

---

## 1. Working with a coding agent

The practices most people are missing. Treat the agent as a disciplined collaborator,
not an autocomplete.

- **Plan before large changes.** The agent proposes an approach and waits for a decision
  before multi-file work. No one-shot, repo-wide changes. *Why: a wrong plan is cheap to
  redirect; a wrong 40-file diff is not.*
- **Pause before anything irreversible or billable.** The agent stops for explicit
  approval before `terraform apply`, pushing to a shared remote, deleting/overwriting, or
  any external side effect. It shows the `plan`/diff first. *Why: approval in one context
  doesn't transfer to the next; the human owns the money and the blast radius.*
- **One step → one PR → the human merges.** The agent opens a PR per build step; the
  human reviews and merges. The agent doesn't self-merge. *Why: the merge is the human's
  control and comprehension checkpoint. It keeps a person in the loop at a real boundary.*
- **Base each new branch off up-to-date `main`.** After a merge, pull before branching the
  next step. *Why: keeps history linear and honest; avoids stacked-branch surprises.*
- **The agent pushes back.** When a request conflicts with the stated goals, the agent
  says so — with concrete numbers/tradeoffs — rather than complying silently. *Why: an
  agent that only agrees is a liability. Example from this build: "host the orchestrator
  on Fargate because it's always-on" was pushed back on with a ~$35–45/mo idle-cost
  breakdown vs. the scale-to-zero goal, and we kept Lambda.*
- **Decisions are recorded, not just made.** Non-obvious choices go in a decision log
  (`docs/ARCHITECTURE.md`): what was chosen, what was rejected, why. Deliberate omissions
  go in an accepted-risks register. *Why: "why we didn't" is as valuable as "what we did,"
  and neither survives in memory.*
- **Verification is the human's, too.** The agent maintains a build log
  (`docs/BUILD_LOG.md`) telling the human exactly where to look (console + CLI) to confirm
  each step is really done. *Why: trust, but verify — cheaply.*

## 2. Git & PR workflow

- **Conventional commits; the message states the decision, not just the diff.**
- **Granular commits on the branch; the step is the merge unit.** Many small commits while
  building (fine-grained rollback + readable history); the PR groups them into one step.
  `main` holds only complete, verified steps. *Why: rolling back half a step leaves `main`
  broken; the step is the right atomic unit. Small commits are the safety net during work.*
- **Branch protection on `main`:** require a PR to merge; no direct pushes.
- **Tag milestones** so there's always a named known-good point to return to.
- **🔒 Placeholders for sensitive data in ALL commit messages and PR text — no
  exceptions.** Account IDs, IAM ARNs/user IDs, emails, secrets, tokens, IPs → write
  `<account-id>`, `<alarm-email>`, `<secret>`. *Why: commit messages and PR bodies are
  permanent and shared; they're a classic, needless leak surface. Write the placeholder
  from the start rather than scrubbing after.* Scan before opening a PR:
  `git grep <value>` on tracked files + `git log main..HEAD`.

## 3. Security & secrets

- **Secrets never in the repo.** Real values live in gitignored files (`.env`,
  `terraform.tfvars`); commit only `*.example` with placeholders. Deployed secrets live in
  a secrets manager, fetched at runtime — never in env vars or CI.
- **Root is break-glass only.** Enable MFA on the root user, give it **no access keys**,
  and use it *only* for the handful of tasks that require root (close account, change
  support plan, first admin-identity bootstrap). Do everyday admin through a dedicated
  **admin IAM user** (MFA-enabled) or an **IAM Identity Center** admin permission set —
  never root. *Why: root has unlimited, irrevocable power with nothing above it; a leaked
  root credential is total, unrecoverable account loss. A separate admin identity is
  MFA-protected and revocable.* Identity ladder: `root` (vault) → `admin` (admin tasks) →
  human dev (assumes the deployer) → runtime roles (least-privilege, in code).
- **No long-lived cloud credentials in CI.** Authenticate via OIDC with a role scoped to
  what it deploys. Flag any IAM policy broader than strictly necessary.
- **Separate provisioning identity from runtime identity — never the same.** The thing
  that *builds* infra (a `deployer` role) must not be the thing the *running app* uses (a
  least-privilege execution role), and vice-versa. *Why: the app should never carry deploy
  power, and a deploy identity should never carry the app's data access. Conflating them
  turns any app compromise into full infra compromise.*
- **Humans assume roles; they don't hold standing power.** Least *standing* privilege: a
  human/CI identity holds little more than `sts:AssumeRole`; the actual permissions live on
  a role that's assumed for temporary credentials. Prefer this (or SSO permission sets) over
  a broad group attached to a user. *Why: temporary, auditable, revocable, smaller attack
  surface.* Name the provisioning role tool-agnostically (`deployer`, not
  `terraform-deployer`) so it's reusable across IaC tools.
- **Provisioning permissions are a bootstrap exception.** You can't provision the very
  permissions you need to provision — an admin creates the deployer role once (script +
  committed policy templates), like the state backend. Everything downstream (runtime roles,
  CI role) is then created *in code* by that role.
- **Verify `.gitignore` before the first push**, and confirm the secret file is actually
  ignored (`git check-ignore`). Scan the tree (incl. notebook output cells) for secrets.
- **Least privilege and encryption everywhere** — at rest and in transit.

## 4. Portability (fork-friendly by construction)

- **Nothing hardcoded to one account/domain.** Resource names derive from a
  `name_prefix` variable; the cloud account ID is *derived* (e.g. Terraform
  `data.aws_caller_identity`), never written down; the domain is a variable with a
  no-domain fallback. *Why: someone should be able to take a cut of the repo and launch
  their own stack without editing hardcoded values or colliding with yours.*
- **Same-origin frontend** calls a relative `/api/*` path, so no absolute backend URL is
  baked into the build.

## 5. Infrastructure as code

- **All infrastructure in code.** If it exists in the cloud, it exists in the IaC. No
  console clicking.
- **`plan` before every `apply`, and the plan is reviewed.** From CI onward, applies run
  in CI, never from a laptop.
- **Remote state is versioned + locked;** bootstrap it once with local state, then migrate.
- **Data-bearing resources carry `prevent_destroy`.** A code rollback never deletes data;
  deleting data is a separate, deliberate, reviewed act.
- **Ship immutable artifacts by digest, never `latest`;** roll back by moving an
  alias/pointer, not by rebuilding.
- **Environments are separate state/directories,** never one shared resource with a name
  suffix. Nothing is tested only in prod.
- **Commit the provider lock file;** gitignore the provider cache and state.
- **CI runs IaC without local `tfvars` (they're gitignored), so variable *defaults* are
  load-bearing.** Anything the pipeline needs must be a workflow-set `TF_VAR_*` or a
  correct per-environment default — never a value only your laptop's tfvars supplies. A
  stale default silently makes CI compute the wrong thing (e.g. one env claiming another's
  domain).
- **A CI deploy role's containment is its OIDC trust, not a hand-minimal policy.** Scope
  it to one repo + the `main` ref; broad managed permissions (e.g. PowerUserAccess) are
  acceptable *if* every mutation is name-prefix-scoped and it can only be assumed from
  that ref. Note PowerUserAccess grants **zero `iam:*`** — IAM reads for `terraform`
  refresh must be added explicitly.
- **Share by-concern modules; never copy-paste environment roots.** Duplicated roots
  drift and double every change. Factor the stack into modules that each own one concern,
  take only variables, and expose outputs; the env root is thin wiring. **Modules never
  reference sibling modules** — the root passes one module's outputs into the next. Place a
  resource in the module that *consumes* it (a function's execution role belongs with the
  function; a CDN→function permission with the CDN) so the module graph stays acyclic.
- **Account-global singletons get their own root + state, not an environment's.** A shared
  container registry, the CI/CD roles, an account-wide budget are one-per-account and
  depended on by every environment. If they live inside one env, tearing that env down
  orphans the shared resource or breaks CI auth. Give them a separate state; other roots
  read them **by name via a `data` source** — depending on the resource existing, not on
  its state.
- **Restructure live infrastructure with state moves, never a teardown.** `moved{}` (within
  a state) and `import{}` / `removed{}` (across states) relocate resources with no
  create/destroy. Gate each step on a plan that reads **zero-change** before applying — a
  running stack is refactored into modules with no downtime, no data loss, and no re-ingest.

## 6. Cost control

- **Cost caps exist before anything can call a model / incur variable spend.** The budget
  alarm is the first real resource written.
- **Prefer scale-to-zero;** nothing always-on unless deliberately justified and recorded.
- **A cost-safety control must be reliable** — e.g. budget alerts via a path with no
  fragile confirmation step; test that caps actually fire.
- **Flag any change that adds recurring cost** in the summary, explicitly.

## 7. Testing & verification — Definition of Done

A step is **not done** on "it compiles" or "the plan applied cleanly."

- **Automated first:** unit/integration/contract tests in the same PR, passing in CI, with
  a coverage floor.
- **Then exercise the real behaviour:** drive the actual flow (invoke it, curl it, hit the
  live resource) and observe the result.
- **Include the negative test:** for any safety/failure property (refusal, guardrail,
  quota, spend cap, auth, lock, eval gate), prove it *blocks/refuses when it should* — a
  control that has never fired is unverified.
- **Idempotency:** a second `apply` shows no drift; an unchanged re-run is a no-op.
- **Verification is scripted, not manual** (`scripts/`), so it runs identically locally and
  in CI. Record the evidence (command + output / screenshot / trace link).
- **Run the automated pipeline end-to-end before declaring it done — locally-passing is
  not CI-passing.** Deploying by hand hides the gaps that only appear when CI runs
  unattended (missing IAM permission, gitignored config, a scan gate that was never
  exercised). Trigger the real workflow and watch it go green through to prod.

## 8. CI/CD pipeline

The pipeline is the enforcement layer for everything above — the standards only hold if a
robot checks them on every change. Two workflows: a **PR gate** (fast, non-deploying,
runs on every pull request) and a **deploy pipeline** (build → dev → gate → prod, runs on
merge to `main`). Deploys happen only from `main`, only through the pipeline, never a laptop.

| Practice | Why |
|---|---|
| **Two workflows: a PR gate and a deploy pipeline.** PRs run cheap checks; merge to `main` triggers build → deploy-dev → gate → promote-prod. | Fast feedback on proposals; production changes only ever originate from a reviewed, merged commit run through the same automated path. |
| **Every PR check blocks merge — none is advisory-only.** Lint + format, type-check, unit/integration tests + coverage floor, dependency audit, IaC `fmt`/`validate`/`tfsec`, and `terraform plan` posted as a PR comment. Branch protection requires them green. | A check that doesn't block merge is documentation, not a gate. The `plan` comment lets a human see the infra diff *before* it applies. |
| **Scan dependencies against a live advisory feed, and expect a green PR to go red with no code change.** `pip-audit` / `npm audit` re-check the locked tree every run; a newly published advisory fails the next PR — even a docs-only one. Fix by bumping to the patched version, never by muting the check. | "Known-vulnerable dependency in production" should be caught by a robot before a human. Yesterday's clean tree is today's vulnerable one — the re-check is the control working, not a flake. |
| **Keep dependencies current on a cadence, not in a panic.** Automated update PRs (Dependabot / Renovate) plus a committed lockfile. | Routine, reproducible bumps beat scrambling when the audit suddenly blocks an unrelated PR. |
| **Pin the tools that gate you** — scanner and Action versions to a fixed version / SHA. | So *unexpected* red is only ever the live advisory feed (deliberate, above), never a scanner or action silently changing its rules mid-stream. A mutable action tag is also a supply-chain hole. |
| **The deploy pipeline is itself gated and self-heals.** Build + scan the immutable image, deploy to dev, run the eval/quality gate (block promotion below threshold), apply to prod **by digest**, smoke-test the live health endpoint, and on any failure move the alias back to the previous version. | Promotion is earned by passing a gate, not by a merge happening. A failed deploy must roll back on its own, not need a human at 2am. |
| **Secret-scan the diff in CI** (e.g. gitleaks / trufflehog), backing the §3 placeholder discipline. | The one time a real credential slips past human review, a robot should catch it before it's public, permanent, and in the git history forever. |

## 9. Documentation artifacts

Keep these alongside the code, updated as you go:

- **`ARCHITECTURE.md`** — decision log (chosen / rejected / why).
- **`BUILD_LOG.md`** — per-step progress + where to verify (console + CLI), for humans.
- **`STANDARD_PRACTICES.md`** — this file; the reusable standards.
- **`ACCEPTED_RISKS.md`** — what was deliberately not built, the rationale, and the trigger
  to revisit.
- **A model/risk card + runbook** for anything user-facing or operational.

## 10. Reversibility & rollback (quick reference)

| To undo… | Do this |
|---|---|
| A merged step | `git revert <sha>` → PR → merge |
| A bad deploy | Move the alias/pointer to the previous immutable version |
| A bad infra change | Revert the IaC PR → `plan` → `apply` |
| A corrupted state file | Restore a prior version from the versioned state store |

Data stores (`prevent_destroy`) are never removed by a rollback.

---

*Living document — append new standards here as they're agreed, with the why.*
