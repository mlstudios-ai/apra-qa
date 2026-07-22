# Accepted risks

Deliberately not built (yet), with rationale and the trigger to revisit. Recording what
we chose **not** to do is part of the engineering (CLAUDE.md §19). Silent omission is the
thing this register exists to prevent.

## Deferred capabilities

| Deferred | Rationale | Trigger to revisit |
|---|---|---|
| AWS WAF | ~$5/mo + per-rule vs a demo budget; quotas + reserved concurrency + global daily cap cover abuse | Evidence of abuse |
| Multi-region | Single-region acceptable for a demo | Not applicable |
| Per-user accounts | Shared demo account is a deliberate UX choice | Real users |
| Blue/green deploy | Alias rollback sufficient at this scale | Real users |
| Fine-tuned embeddings | Hosted embeddings adequate; cost + time | Retrieval quality plateau |
| Human eval loop | No domain experts available | Production use |

## Security-scan deferrals (tfsec ignores)

Each carries an inline `#tfsec:ignore:` at the resource with the same rationale.

| Rule | Resource | Rationale | Trigger |
|---|---|---|---|
| AVD-AWS-0132 (S3 CMK) | state bucket | SSE-S3 (AES256) sufficient for state; CMK adds cost/rotation | CMK compliance requirement |
| AVD-AWS-0089 (S3 access logging) | state bucket | Needs a separate logs bucket (bootstrap chicken-and-egg); CloudTrail covers S3 data events | Audit requirement |
| AVD-AWS-0023 (DynamoDB CMK) | lock table | Transient lock rows; CMK unwarranted | CMK compliance requirement |
| AVD-AWS-0024 (DynamoDB SSE) | lock table | Default AWS-owned-key encryption sufficient | Compliance requirement |
| AVD-AWS-0025 (DynamoDB PITR) | lock table | Holds only transient locks; PITR pointless | If the lock table ever stores durable data (it won't) |

## Other accepted risks

- **CI role uses `ReadOnlyAccess` (account-wide read).** The GitHub Actions CI role can
  *read* (never mutate) any resource in the shared dev account — broad, but standard for a
  `terraform plan` role; it excludes all writes and secret VALUES. *Trigger:* tighten to a
  scoped read policy if the account holds sensitive unrelated resources.
- **tfsec, not Trivy.** tfsec is in maintenance mode (superseded by Trivy) but is what
  CLAUDE.md §15 specifies and still works. *Trigger:* migrate to `trivy config` if tfsec is
  fully retired.
- **Deployer trust policy has no MFA/ExternalId condition.** Kept frictionless for frequent
  local Terraform runs in a dev account. *Trigger:* production or shared use.
