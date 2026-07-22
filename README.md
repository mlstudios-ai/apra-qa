# APRA-QA

A retrieval-augmented chat assistant for Australian prudential standards, with a
side-by-side view of how different grounding strategies change the answer.

**[Live demo →](#)**

---

## What it does

Ask a question about Australian prudential regulation. The assistant retrieves the
relevant standards and answers from them, with citations to the source standard and
clause.

Toggle **Compare strategies** and the same question is answered four ways at once, so
you can see what grounding actually does:

| | Retrieval | Model knowledge |
|---|---|---|
| **Strict** | ✅ | ❌ restricted |
| **Passive** | ✅ | ✅ |
| **Prompt only** | ❌ | ✅ |
| **Raw query** | ❌ | ✅ |

Ask something the corpus covers and all four look reasonable. Ask something
plausible but outside it — *"what is the anti-competitive law in America?"* — and
only strict mode says it doesn't know. The rest answer confidently from the model's
own knowledge, in the same authoritative tone, with nothing to signal the difference.

That gap is the reason grounding is a prompt-level control and not something you get
for free by adding a vector store.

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

Removing instruction 2 is the entire difference between the strict and passive
configurations. Same model, same retriever, same context, same `k`.

The comparison view exists to make that visible. On an in-corpus question all four
configurations look fine. On a plausible question outside the corpus, only strict
refuses — the others answer confidently from parametric knowledge with nothing to
mark the difference.

The practical conclusion: grounding is a **prompt-level control**, it is cheap, and
it is not guaranteed by anything in the architecture. Systems that depend on it need
verification, not trust.

---

## Architecture

```
Next.js SPA (static export → S3, served via CloudFront)
   └─ Cognito — JWT auth
        └─ Lambda Function URL [streaming] — FastAPI + LangGraph
             ├─ DynamoDB   state · quota · audit log
             ├─ Pinecone   vector store
             ├─ S3         source documents
             ├─ Bedrock    embeddings · inference · guardrails  (ap-southeast-2)
             └─ Langfuse   tracing

Langfuse tracing · CloudWatch metrics · Terraform IaC
```

Serverless end to end. Scale-to-zero, no idle compute, hard spend caps.

Everything runs in **ap-southeast-2 (Sydney)** — Bedrock inference and embeddings in-region
for low latency and in-country data residency (an `au.` inference profile). A grounded,
cited answer streams its first token in **~3s warm**, and because a RAG turn is inherently
multi-step, the stream emits progress (*Understanding… → Found N passages… → Drafting…*) so
the first feedback is immediate rather than a blank wait.

**Agent**

LangGraph handles orchestration. Strict mode is a linear retrieve → reorder →
generate → guardrail → cite path, where `reorder` reassembles chunks sharing a
`doc_id` into `chunk_index` order before generation. Comparison mode fans out after
retrieval so all four strategies share one retrieval pass and run concurrently,
streaming into the UI as they complete.

**Operations**

- Every request traced in Langfuse — per-node token cost and latency
- Every query, retrieved chunk set and response written to an audit log
- LLM-as-judge evaluation runs in CI; deploys are blocked below threshold
- Per-session question quota and a global daily spend cap
- Least-privilege IAM per function, secrets in Secrets Manager
- All infrastructure in Terraform

---

## Stack

Python · FastAPI · LangGraph · AWS Lambda · Bedrock · Pinecone · DynamoDB · Cognito ·
Terraform · Langfuse · Next.js · TypeScript

## Running it

The backend runs locally against real Bedrock + Pinecone (copy `.env.example` → `.env` and
fill in). The Sydney region + streaming above are what you'll see.

```
cd backend && uv sync --extra dev

scripts/serve.sh          # FastAPI on :8080, streaming
# then, in another shell — note a unique thread_id per conversation:
curl -N -X POST localhost:8080/api/chat -H 'content-type: application/json' \
  -d '{"message":"What are the capital adequacy requirements for ADIs?","thread_id":"t1"}'
curl localhost:8080/api/health

scripts/agent.sh "What does APS 110 require?"   # one-shot CLI (traced to Langfuse)
scripts/eval.sh --slice refuse                  # eval harness (LLM-as-judge)
```

The Docker image (`backend/Dockerfile`, Lambda Web Adapter) is the same image that deploys
to Lambda — build it to confirm local/deployed parity.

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

**Anna Huang** — [LinkedIn](https://linkedin.com/in/ayhh) ·
[GitHub](https://github.com/mlstudios-ai)
