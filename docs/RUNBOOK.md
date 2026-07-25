# RUNBOOK — APRA-QA operations

On-call reference for the alarms (§16) and the disaster-recovery rebuild (§16). Written so
someone who did not build this can diagnose and fix. Alarms notify the SNS topic
`apraqa-<env>-alarms` by email.

- **Prod:** https://apraqa.mlstudios.ai · **Dev:** https://dev.apraqa.mlstudios.ai
- **Region:** ap-southeast-2 (edge/ACM in us-east-1)
- **Health:** `GET /api/health` → `{"status":"ok","components":{"pinecone":"ok","bedrock":"ok"}}`
- **Traces:** Langfuse (session = server session id); **logs:** CloudWatch
  `/aws/lambda/apraqa-<env>-api` (correlation id per line); **audit:** DynamoDB
  `apraqa-<env>-audit`.
- **Fast levers:** roll back = move the `live` alias to the previous version
  (`aws lambda update-alias --function-name apraqa-<env>-api --name live
  --function-version <N>`); kill switch = set the API Lambda reserved concurrency to 0.

---

## Alarms

### lambda-errors  <a id="lambda-errors"></a>
**Means:** API Lambda raised >3 errors in 5 min. **Diagnose:** CloudWatch Logs for the
function, filter `ERROR` / a correlation id; common causes are a Bedrock/Pinecone outage
(check `/api/health`) or a bad deploy. **Fix:** if it started right after a deploy, roll
the `live` alias back to the previous version (immediate). Otherwise confirm the
downstream (Bedrock, Pinecone) and the app secret is intact.

### latency (lambda-p99-latency)  <a id="latency"></a>
**Means:** p99 duration > 30s across 10 min. **Diagnose:** distinguish cold starts (spiky,
correlated with low traffic — scale-to-zero, accepted) from sustained slowness (Bedrock
throttling, a slow model, or a large retrieval). Check Langfuse per-node latency. **Fix:**
sustained → check Bedrock service health and `retrieval_top_k`; a cold-start complaint is
the Step-15 provisioned-concurrency lever, not an incident.

### throttles (lambda-throttles)  <a id="throttles"></a>
**Means:** requests throttled — reserved concurrency (2) exhausted. **Diagnose:** genuine
demand vs abuse — check the requests-by-path panel and source IPs in the CloudFront logs.
**Fix:** legitimate → raise `api_reserved_concurrency` (weigh the spend cap). Abuse →
lower it or set it to 0 (kill switch) and consider the deferred WAF (ACCEPTED_RISKS).

### dynamodb-throttling  <a id="dynamodb-throttling"></a>
**Means:** a DynamoDB table (checkpoints/quota/audit) throttled. On PAY_PER_REQUEST this
is rare (a hot partition or a sudden burst). **Diagnose:** which table (alarm name suffix).
**Fix:** usually transient; if sustained, the quota/checkpointer key design spreads load
by session/thread — investigate a single abusive session.

### spend-cap (spend-near-cap)  <a id="spend-cap"></a>
**Means:** estimated daily model spend passed 80% of the cap. The hard cap (§13) will
soon refuse users with "demo limit reached". **Diagnose:** the estimated-spend panel and
the audit table for volume; normal demand vs a loop/abuse. **Fix:** expected under real
interest — no action, it resets at 00:00 UTC. To raise the ceiling, bump
`global_daily_spend_cap_usd`. To verify the hard stop still fires, see the cap drill in
BUILD_LOG Step 11.

### block-rate (guardrail-block-rate)  <a id="block-rate"></a>
**Means:** >40% of requests refused/blocked over 15 min (on >5 requests). A spike means
**retrieval degraded** (bad or missing index data) or **someone is probing** with
out-of-corpus / advice questions. **Diagnose:** sample the audit table's `path` +
`guardrail_reason`; `input:*` = advice/attack screening (probing), grounding/threshold =
retrieval. Check the Pinecone index (`scripts/ingest.sh search "capital adequacy"`).
**Fix:** retrieval → verify the index (2,430 vectors, ns v1) and re-ingest if degraded
(below). Probing → expected on a public endpoint; the guardrails are doing their job.

---

## Disaster recovery — full rebuild

**Principle (§16):** the entire stack is reproducible from `terraform apply` + a
re-ingest. State (S3) and the container image (ECR) are the only durable prerequisites;
everything else is declared. **Tested once in dev — see BUILD_LOG Step 13.**

**Prerequisites:** the remote-state bucket + lock table (bootstrap, Step 1) exist; the
deployer role is assumable; `.env` holds Pinecone + Langfuse keys. The ECR repo + CI/deploy
roles are recreated by the `global` root below — only the image *content* (or a
rebuild+push) is needed.

**Rebuild an environment:**
```
scripts/tf.sh global apply                                     # account-global: ECR, CI/deploy roles, budget (before any env)
scripts/tf.sh <env> apply -var api_image_digest=<sha256:...>   # recreate the env's resources
scripts/put-secrets.sh                                          # TF_ENV=<env> — Pinecone/Langfuse
scripts/setup-demo-user.sh                                      # TF_ENV=<env> — demo password
scripts/deploy-env.sh <env> <sha256:...>                        # alias → live, smoke
```

**Re-ingest the corpus (only if the Pinecone index was lost):**
```
scripts/ingest.sh ingest --namespace v1 --force                # 91 docs, 2,430 vectors
scripts/ingest.sh search "capital adequacy for ADIs"           # sanity: relevant hits
```
Pinecone is external to the AWS stack, so a normal AWS-side DR does **not** touch it.

**Confirm recovery:** `scripts/smoke.sh <app-url>` passes, and a known question answers
correctly:
```
scripts/chat.py https://<env-url>     # ask "minimum capital ratios under APS 110?" → APS 110 cited
```

**Rollback (not a rebuild):** a bad release is an alias move, seconds, no rebuild:
`aws lambda update-alias --function-name apraqa-<env>-api --name live --function-version <prev>`.
