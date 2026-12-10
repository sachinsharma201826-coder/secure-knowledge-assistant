# Phase 1: Plan

## 1. Goal

Build a **Secure Knowledge Assistant** that answers employee questions from company documents and:

1. Cites the document **and section** behind every answer.
2. Shows a user only the content their team is allowed to see. This is enforced **in server code**, never by a prompt.
3. Says **"I don't know"** when the allowed documents don't contain the answer. The reply is identical for missing and restricted content.
4. Works both as a **Claude tool (MCP server)** and as an **HTTP API (`POST /ask`)** for company apps.

## 2. Requirements traceability

| # | Requirement (from problem statement) | Where it is met |
|---|---|---|
| R1 | Split documents by section, keep team/date/version metadata | `ska/ingestion.py` |
| R2 | Embeddings + rerank | `ska/retrieval.py` (BM25 + bge-small dense, RRF fusion, cross-encoder rerank) |
| R3 | Only latest version searchable | `ska/ingestion.py` (version resolution per `doc_id`) |
| R4 | MCP tools `search_knowledge`, `get_document_section`, `list_sources` | `ska/mcp_server.py` |
| R5 | Team comes from the API key, never from the question | `ska/auth.py`, plus `Principal` passed into `KnowledgeService` |
| R6 | LangGraph agent: route, check, rewrite once, answer with citations, refuse | `ska/agent/graph.py` |
| R7 | `POST /ask` with API-key auth, Docker | `ska/api.py`, `Dockerfile`, `docker-compose.yml` |
| R8 | Server-side access control | `ska/service.py` is the single enforcement point (ACL filter applied **before** scoring) |
| R9 | Generic "not found" (no existence leak) | `ska/service.py` `NOT_FOUND` constant, same status code, constant-time-ish path |
| R10 | Audit log: time, team, tool, query, outcome; no raw keys or restricted content | `ska/audit.py` (JSONL, key fingerprint only) |
| R11 | Evaluation report: retrieval accuracy, answer accuracy | `eval/run_eval.py` writes `reports/evaluation_report.md` |
| R12 | README + graph diagram, public repo, `docker compose up`, screen recording | `README.md`, `docs/graph.mmd`, `docker-compose.yml` |

## 3. Phases

| Phase | Output |
|---|---|
| 1. Planning | This document |
| 2. Architecture | `docs/02_ARCHITECTURE.md` (components, data flow, security design, graph) |
| 3. Implementation | `ska/` package: ingestion, retrieval, access control, service, agent, API, MCP |
| 4. Testing | `tests/` (pytest): unit tests plus security tests for A1–A6 and Part F |
| 5. Evaluation | `eval/run_eval.py` (44 questions + 6 attacks), `eval/chunking_experiment.py` |
| 6. Packaging | Dockerfile, docker-compose, README, demo script for the recording |

## 4. Key decisions

| Decision | Choice | Why |
|---|---|---|
| Language/runtime | Python 3.12 | Mature LangGraph, MCP SDK and FastAPI support |
| Embeddings | `BAAI/bge-small-en-v1.5` via **fastembed** (ONNX) | Small (~70 MB), CPU-only, no torch, so the Docker image stays light |
| Lexical | BM25 (`rank-bm25`) | Numbers and exact terms ("Band C", "Severity 1") matter a lot here |
| Fusion | Reciprocal Rank Fusion | Robust, no score calibration needed |
| Reranker | `ms-marco-MiniLM-L-6-v2` cross-encoder via fastembed | Fixes the precision traps (similar numbers in nearby sections) |
| Vector store | In-memory NumPy matrix | About 300 chunks, so a DB adds nothing. The interface allows swapping in a DB later. |
| LLM | Pluggable: Claude (`ANTHROPIC_API_KEY`) or Gemini (`GEMINI_API_KEY`), sharing one prompt/schema base class; otherwise a deterministic **extractive** mode | Runs and passes tests with no key; not tied to one provider |
| Agent | LangGraph `StateGraph` | Required. Explicit nodes make the control flow auditable. |
| MCP transport | Streamable HTTP mounted at `/mcp` (key in `X-API-Key` header), plus stdio for Claude Desktop (key from env) | Lets the same server return 401 to callers with no key or a bad key |
| Key storage | SHA-256 hashes in `config/api_keys.json`, with a `revoked` flag | Raw keys never stored or logged |
| Chunking | `##` section for normal docs; `###` subsection for the handbook (parent chapter kept as context) | Supported by the chunking experiment (see eval report) |

## 5. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Prompt injection inside a document (holiday list) | Retrieved text is wrapped as untrusted data in the prompt. Even if the LLM obeys it, the LLM **can't** reach restricted text, because it was filtered out before retrieval. |
| Superseded Leave Policy v1 answers "20 days" | Only the highest version per `doc_id` is indexed. |
| Handbook only *points* to restricted docs (Q41, Q42, Q44) | The grader requires the answer to be stated in the text, so a pointer is not an answer. Numeric questions need a number in the evidence. |
| Timing or status side channels on ID guessing | One code path, one message and one status code for "missing" and "forbidden". The lookup always runs before the ACL check. |
| Keys leaking into logs | Only a fingerprint (first 8 hex characters of the SHA-256 hash) and the key id are logged. |
| No LLM key available | Extractive mode keeps the whole system working and testable. |
