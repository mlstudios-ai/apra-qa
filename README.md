# APRA-QA

### ▶ Live: **[apraqa.mlstudios.ai](https://apraqa.mlstudios.ai)** — auto-login, 50 messages per session

A retrieval-augmented chat assistant for Australian prudential (APRA) standards. It
answers **strictly from the retrieved standards** — citing the source standard and clause,
or explicitly declining when the corpus doesn't cover the question. Deployed serverless on
AWS behind an eval-gated CI/CD pipeline.

The interesting part is the distance covered: taking a grounding technique from a notebook
to a **deployed, auditable, cost-capped system** — with the verification a regulated domain
needs (an eval gate, guardrails, refusal as a first-class path), full observability, and
everything in Terraform behind OIDC-only CI. Turning *"the idea works"* into *"you can
deploy it and trust it"* is most of the real work, and it's what this repo is.

> **Status:** live in production (Sydney), deployed end-to-end by the pipeline — API, edge,
> auth, quotas, observability, and the web UI (Next.js + Tailwind, streaming chat with a
> source-document reference panel). The strategy comparison lives in the notebook.

---

## What it does

Ask a question about Australian prudential regulation. The assistant retrieves the
relevant standards and answers from them, citing the source standard and clause. Ask
something plausible but outside the corpus — *"what is the anti-competitive law in
America?"* — and it declines rather than answering from the model's own knowledge.

That refusal is the product. Retrieval alone doesn't ground a model: it retains everything
from pre-training and will answer confidently from it, in the same authoritative tone,
unless the system is built to stop it. Grounding is a control you **engineer and verify**,
not a property you get for free by adding a vector store — and in a regulated domain,
confidently answering outside the evidence base is the failure that matters. The rest of
this README is how.[^compare]

[^compare]: A notebook (`notebooks/apra_qa.ipynb`) answers the same question under four
grounding strategies — strict, passive, prompt-only, and raw — where only strict declines
on an out-of-corpus question. The deployed service runs strict.

---

## Techniques

### Chunking — preventing cross-document contamination

The default path in most RAG implementations loads a corpus, concatenates it, then
splits. That produces chunks that span document boundaries. In a regulatory corpus
this is a correctness failure rather than a quality one: a single chunk can read as
one continuous provision while actually containing the tail of one standard and the
head of another. The model has no way to detect it, and the resulting answer is
confidently wrong.

Each document is chunked **independently**, so no chunk ever spans two standards.

- `RecursiveCharacterTextSplitter`, 2048 characters, 400 overlap — large chunks
  because regulatory provisions lose meaning when fragmented
- Overlap within a document only, never across
- Ingested as `.docx` rather than PDF, preserving headings and structure that are
  lost when flattening to plain text
- Each chunk carries `doc_id` and `chunk_index`

The index metadata matters at retrieval time: passages from the same standard are
reassembled in **document order** before generation, not similarity order. Sequential
provisions read as sequential provisions.

### Prompting — hallucination prevention

Retrieval does not make a system grounded. The model retains everything from
pre-training and will draw on it freely unless instructed otherwise — in the same
register, indistinguishable from retrieved content.

Three instructions do the work:

1. **Role** — establishes domain and register
2. **Source restriction** — answer *from the retrieved context*, not general knowledge
3. **Explicit refusal** — "if you don't have the answer, say so"

Removing instruction 2 is the entire difference between a grounded answer and a confident
ungrounded one — same model, same retriever, same context, same `k`. On an in-corpus
question the difference is invisible; on a plausible out-of-corpus question, one refuses
and the other fabricates in the same authoritative register. The control is cheap; the
failure is silent. That asymmetry is why it has to be verified, not trusted — which is the
next section.

The practical conclusion: grounding is a **prompt-level control**, it is cheap, and
it is not guaranteed by anything in the architecture. Systems that depend on it need
verification, not trust.

### Verification — scoring and guardrails

Chunking, retrieval, and prompting produce the answer; they don't prove it stayed in its
context. In a regulated domain that proof has to be measured, independently and on every
deploy — three controls do it:

- **Retrieval-score gate** — if the top match scores below a threshold, the corpus is
  treated as silent and the turn refuses *before* generation. Out-of-corpus questions
  score visibly lower than in-corpus ones; refusal is the cheap, early exit.
- **Independent guardrails** — an **input** guardrail screens the question (PII masking,
  prompt-injection, personalised-advice); an **output** grounding check (Bedrock
  contextual grounding) can verify the drafted answer against the passages independently
  of the model. It over-blocked heavy paraphrase, so it is provisioned but off by default,
  with grounding resting on the prompt + retrieval gate — a documented, one-flag decision.
- **An eval gate** — an LLM-as-judge suite (accuracy, citation, and a refusal-safety
  slice) runs in the deploy pipeline and **blocks promotion to prod below threshold**.
  Grounding quality is a measured, versioned property, checked on every release. The
  question set is **derived from the corpus itself** — reference answers extracted from the
  standards the app retrieves from, so a correct grounded answer can actually match — plus
  out-of-corpus negatives whose only correct response is a refusal. It's two-tiered: a
  ~300-question benchmark run on demand, and a sampled ~50-question subset the gate runs on
  every merge, keeping promotion fast without thinning the safety slice.

---

## Architecture

```mermaid
flowchart LR
    user(["User · browser"]) -->|HTTPS| cf["CloudFront<br/>one distribution · OAC"]
    cf -->|"Web UI /*"| s3[("S3 — Next.js static export")]
    cf -->|"/api/*"| lam["Lambda Function URL<br/>FastAPI + LWA · streaming"]
    lam --> cog["Cognito — JWT auth"]
    lam --> lg["LangGraph agent"]
    lg --> pc[("Pinecone — vectors")]
    lg --> br["Bedrock — inference · guardrails"]
    lg --> ddb[("DynamoDB<br/>checkpointer · quota · audit")]
    lg -. traces .-> lf["Langfuse"]
    lam -. metrics .-> cw["CloudWatch — alarms · dashboard"]
```

One CloudFront distribution fronts both origins (same-origin, no CORS); both are locked to
it via Origin Access Control, so neither the bucket nor the Function URL is reachable
directly. Langfuse tracing · CloudWatch alarms + dashboard · all infra in Terraform ·
OIDC-only deploys.

Serverless end to end. Scale-to-zero, no idle compute, hard spend caps. Everything —
API, edge, auth, quotas, observability, and the static frontend — is deployed to production.

Everything runs in **ap-southeast-2 (Sydney)** — Bedrock inference and embeddings in-region
for low latency and in-country data residency (an `au.` inference profile). A grounded,
cited answer streams its first token in **~3s warm**, and because a RAG turn is inherently
multi-step, the stream emits progress (*Thinking… → Found N passages… → Drafting…*) so
the first feedback is immediate rather than a blank wait.

**Agent**

```mermaid
flowchart LR
    t(["turn"]) --> a{"agent<br/>regulatory?"}
    a -->|general| cv["converse"] --> e(["END"])
    a -->|regulatory| rt["retrieve"]
    rt -->|no relevant context| rf["refuse"]
    rt --> ro["reorder"] --> gn["generate"] --> gd{"guardrail"}
    gd -->|grounded| ci["cite"] --> e
    gd -->|"ungrounded / blocked"| rf --> e
```

LangGraph orchestrates a linear strict path: retrieve → reorder → generate → guardrail →
cite, where `reorder` reassembles chunks sharing a `doc_id` into `chunk_index` order
before generation. An **input guardrail** screens the question (PII, prompt-injection,
personalised-advice) before retrieval; grounding itself is enforced by the strict prompt
plus a retrieval-score threshold — the independent Bedrock contextual-grounding check is
provisioned but off by default (it over-blocked correct paraphrase; see `MODEL_CARD.md`).
The four-strategy comparison is the notebook, not a live mode.

**Operations**

- Every request traced in Langfuse — per-node token cost and latency
- Every query, retrieved chunk set and response written to an audit log
- LLM-as-judge eval gate in the deploy pipeline; prod promotion is blocked below threshold
- Per-session question quota and a global daily spend cap (both fire before the model)
- CloudWatch alarms + dashboard, SNS notifications, a tested DR rebuild
- Least-privilege IAM per function, secrets in Secrets Manager, OIDC-only CI (no stored keys)
- All infrastructure in Terraform, promoted by image digest with alias rollback

---

## Stack

| Concern | Choice |
|---|---|
| Agent orchestration | LangGraph (tool-calling loop, typed state) |
| LLM + embeddings | Amazon Bedrock |
| Safety | Bedrock Guardrails (contextual grounding) |
| Vector store | Pinecone serverless |
| Observability | Langfuse + CloudWatch |
| API | FastAPI on Lambda via AWS Lambda Web Adapter |
| Frontend | Next.js static export → S3 (+ Tailwind) |
| IaC | Terraform |
| CI/CD | GitHub Actions, OIDC to AWS |
| Languages | Python 3.12 · TypeScript |

**AWS services**

- **Bedrock** — generation, embeddings, and Guardrails
- **Lambda** — API (FastAPI + LWA, streaming) and a second ingestion Lambda from the same image
- **ECR** — container image (zip limit exceeded by LangGraph deps)
- **DynamoDB** (on-demand) — LangGraph checkpointer, quota, audit trail, query cache
- **CloudFront** — single distribution fronting both the SPA (S3) and the API (Function URL), via OAC
- **S3** — Next.js static export, plus access logs and Terraform state
- **ACM** — TLS cert for `apraqa.mlstudios.ai` (in `us-east-1`, CloudFront requirement)
- **Route53** — DNS in the existing `mlstudios.ai` hosted zone
- **Cognito** — user pool, JWT auth (one shared demo user)
- **Secrets Manager** — demo credentials and secrets
- **CloudWatch** — logs, alarms, dashboard
- **SNS** — alarm notifications to email
- **AWS Budgets** — spend cap / budget alarm
- **IAM + OIDC** — CI/deploy roles, no long-lived credentials

Everything scales to zero — no always-on compute; the system is entirely request-driven.

## Running it

A fresh clone can build the whole thing — the corpus (`dataset/`) and eval set are
committed. Copy `.env.example` → `.env` and fill in (Bedrock via AWS creds, Pinecone,
Langfuse), then:

```
scripts/ingest.sh ingest            # extract → chunk → embed → Pinecone (once)

cd backend && uv sync --extra dev
scripts/serve.sh                    # FastAPI on :8080, streaming
scripts/chat.py                     # interactive client — one conversation per run
scripts/eval.sh                     # full benchmark (~300, LLM-as-judge)
scripts/eval.sh --gate              # the fast subset the deploy gate runs (~50)
scripts/eval.sh --slice refuse      # safety slice only
```

`scripts/chat.py` also drives the **deployed** service (auto-login, streaming, live quota):

```
scripts/chat.py https://apraqa.mlstudios.ai
```

The Docker image (`backend/Dockerfile`, Lambda Web Adapter) is the same image that runs on
Lambda — local and deployed are byte-identical. Deploys go through CI, never a laptop:
`gh workflow run deploy.yml` builds → deploys dev → runs the eval gate → promotes prod
(image by digest, alias rollback on a failed smoke).

---

## Limitations

- **Shared demo account** with a per-session quota and global spend cap. Not
  multi-tenant.
- **Static corpus.** No live sync with APRA publications — answers may not reflect
  recent amendments.
- **Not regulatory advice.** A technical demonstration, not a compliance tool.
- **Grounding is prompt-enforced.** Strict mode reduces ungrounded answers; nothing
  in the architecture guarantees it. That's the point of the comparison.
- **Retrieval is good, not optimised.** Domain-tuned embeddings and hybrid search
  would improve it.

**Out of scope:** multi-tenancy, fine-tuning, document upload, live corpus sync,
conversation management, anything always-on.

---

## License & attribution

Released under the [MIT License](LICENSE) — © 2026 Anna Huang. Free to use, modify,
and build on, including commercially; retain the copyright notice.

Published as a reference implementation of enterprise-grade practice applied to an
agentic RAG system. The APRA prudential standards it indexes are © the Australian
Prudential Regulation Authority and are not covered by this license. This is a
technical demonstration, **not regulatory or compliance advice**.

---

**Anna Huang** — [LinkedIn](https://linkedin.com/in/ayhh) ·
[GitHub](https://github.com/mlstudios-ai)
