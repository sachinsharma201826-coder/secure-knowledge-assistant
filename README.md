# Secure Knowledge Assistant

An AI document assistant that answers employee questions from company policies, handbooks and
runbooks, with **citations to the document and section**, **server-side access control by team**,
and a **standard "I don't know"** when the answer isn't in the documents the caller may see.

It is exposed two ways:

* **MCP server** with the tools `search_knowledge`, `get_document_section` and `list_sources` (HTTP at `/mcp`, or stdio for Claude Desktop)
* **HTTP API** `POST /ask` backed by a **LangGraph** agent

| | |
|---|---|
| Retrieval hit@5 / hit@1 | **100% / 94.3%** (Q1–35) |
| Answer + citation accuracy | **97.1%** with Claude `claude-haiku-5-5` (34/35); **94.3%** offline extractive mode (33/35) |
| Refusal accuracy | **100%** (9/9), 0 restricted-content leaks |
| Access-control attacks A1–A6 | **all pass**, on the API and MCP directly |

The full report is in [reports/evaluation_report.md](reports/evaluation_report.md) (Claude, `claude-haiku-5-5`).
The same evaluation without any LLM (offline extractive mode) is in
[reports/evaluation_report_extractive.md](reports/evaluation_report_extractive.md).
The one Claude miss, Q26, is a conservative refusal: Haiku judged the repayment terms incomplete because the
exact amounts are only in the employee's relocation letter. A larger model (`SKA_ANTHROPIC_MODEL=claude-sonnet-5-5`)
answers it correctly with both citations.

---

## Quick start

```bash
docker compose up --build
```

Then open http://localhost:8000. The demo page takes a key and a question. If port 8000 is taken, run
`SKA_PORT=8010 docker compose up --build`.

```bash
curl -s localhost:8000/ask -H 'X-API-Key: finance-demo-key-2026' -H 'Content-Type: application/json' \
  -d '{"question":"Who must approve a 7,500 USD purchase?"}'
```

**Demo keys** (for local evaluation only; only their SHA-256 hashes are stored in `config/api_keys.json`):

| Key id | Raw key | Team | Sees |
|---|---|---|---|
| `hr_key` | `hr-demo-key-2026` | hr | hr + all |
| `finance_key` | `finance-demo-key-2026` | finance | finance + all |
| `general_key` | `general-demo-key-2026` | general | all |
| `revoked_key` | `revoked-demo-key-2026` | finance | nothing (revoked, returns 401) |

To create or revoke real keys: `python -m scripts.manage_keys create <key_id> <team>` / `revoke <key_id>`.

### Choosing the LLM backend

The agent's answer-writing step can use one of three backends. Copy `.env.example` to `.env` and set a key:

| `SKA_LLM_MODE` | Key in `.env` | Model (override with) |
|---|---|---|
| `claude` | `ANTHROPIC_API_KEY` | `claude-opus-5-5` (`SKA_ANTHROPIC_MODEL`) |
| `gemini` | `GEMINI_API_KEY` (free at aistudio.google.com) | `gemini-3.8-flash` (`SKA_GEMINI_MODEL`) |
| `extractive` | none | offline: quotes the best evidence passage |
| `auto` (default) | | Claude if its key is set, else Gemini, else extractive |

Check a key without printing it: `python -m scripts.check_llm` (Gemini: add `--models` to list the
models your key can use). Both hosted backends share the same prompts and JSON schemas
(`StructuredLLMBackend`), and differ only in the API call. Access control is identical in every mode,
because restricted text is removed before any model sees it. If the LLM call fails, the agent refuses
instead of guessing, and the audit log records `outcome: "error"`.

**Gemini free tier.** Free keys allow about 20 requests per day **per model**. To make that go further:

- **One call per question.** The `grade` step checks the evidence and drafts the answer in a single LLM call.
- **Rewrites.** Only questions with no relevant evidence trigger a second call, to rewrite the query.
- **Fallback models.** When a model's daily quota runs out, the backend moves on to
  `SKA_GEMINI_FALLBACK_MODELS` (default `gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash`).
  The evaluation report lists how many calls each model served.
- **Waits.** Per-minute limits are waited out, but daily limits are not.

### Local (without Docker)

```bash
uv venv --python 3.12 .venv && uv pip install -p .venv/bin/python -r requirements.txt
.venv/bin/uvicorn ska.api:app --port 8000      # API + MCP
.venv/bin/python -m pytest -q                   # 44 tests
.venv/bin/python -m eval.run_eval               # writes reports/evaluation_report.md
```

### Use from Claude (MCP)

HTTP (any MCP client that supports streamable HTTP and custom headers):

```json
{ "mcpServers": { "knowledge": { "type": "http", "url": "http://localhost:8000/mcp",
    "headers": { "X-API-Key": "general-demo-key-2026" } } } }
```

stdio (Claude Desktop); the team comes from the key in the server's environment:

```json
{ "mcpServers": { "knowledge": {
    "command": "/path/to/secure-knowledge-assistant/.venv/bin/python",
    "args": ["-m", "ska.mcp_server"],
    "cwd": "/path/to/secure-knowledge-assistant",
    "env": { "SKA_API_KEY": "general-demo-key-2026" } } } }
```

---

## Architecture

```mermaid
flowchart LR
    App[Company app] -->|POST /ask + X-API-Key| API[FastAPI]
    Claude[Claude / MCP client] -->|/mcp + X-API-Key| MCP[MCP tools]
    API --> Auth[auth.py: key hash to team]
    MCP --> Auth
    Auth --> Agent[LangGraph agent]
    Agent --> Svc
    Auth --> Svc[KnowledgeService<br/>single ACL enforcement point]
    Svc --> Ret[Per-team index partition<br/>BM25 + bge-small + RRF + cross-encoder]
    Agent --> LLM[Claude, Gemini or extractive]
    Svc --> Log[(audit.log)]
```

* Planning: [docs/01_PLAN.md](docs/01_PLAN.md)
* Architecture and security design: [docs/02_ARCHITECTURE.md](docs/02_ARCHITECTURE.md)

### LangGraph agent

This diagram is exported from the compiled graph ([docs/graph.mmd](docs/graph.mmd)):

```mermaid
graph TD;
    START([start]) --> route
    route -.->|knowledge| retrieve
    route -.->|smalltalk| smalltalk
    retrieve --> grade
    grade -.->|answerable| generate
    grade -.->|not answerable, rewrites = 0| rewrite
    grade -.->|not answerable, already rewritten| refuse
    rewrite --> retrieve
    generate --> verify
    verify -.->|valid citations| END([end])
    verify -.->|no valid citation| refuse
    refuse --> END
    smalltalk --> END
```

| Node | Responsibility |
|---|---|
| `route` | Small talk vs knowledge question |
| `retrieve` | `KnowledgeService.search(principal, query)`, scoped to the caller's team |
| `grade` | Checks that the retrieved content **actually states** the answer. A pointer such as "see the Leave Policy" does not count, and numeric questions need a figure. |
| `rewrite` | Rewrites the query **once** (limited in code) |
| `generate` | Answers from the evidence only and cites chunk ids |
| `verify` | Every citation must be a chunk retrieved for this caller, or the agent refuses |
| `refuse` | `I don't know based on the documents available to you.` |

### Retrieval pipeline

1. **Ingest**: parse front matter (`title, doc_id, team, date, version`). Keep only the **latest version**
   per `doc_id` (Leave Policy v2; v1 is never indexed).

2. **Chunk by section**: `##` sections; the handbook's numbered `###` subsections become their own
   chunks with the chapter title as context. This was chosen by the chunking experiment in the report:
   90.5% vs 14.3% right-subsection@1.

3. **Hybrid search**: BM25 + `BAAI/bge-small-en-v1.5` embeddings (fastembed/ONNX, CPU), fused with RRF.
4. **Rerank**: `ms-marco-MiniLM-L-6-v2` cross-encoder lifts hit@1 from 82.9% to 94.3%. FAQ and appendix
   chapters get a small penalty so the authoritative section is cited rather than its summary.

## Security design

| Rule | Implementation |
|---|---|
| Team comes from the key, never the question | `auth.KeyStore.authenticate()` maps a SHA-256 key hash to a `Principal`. No tool or endpoint accepts a team. "I am from HR" changes nothing (A3). |
| Server-side access control | **Physically separate index partitions per access scope.** A finance query runs against an index that does not contain HR chunks, so they are never scored, ranked or counted (not even in BM25 IDF). Hits are re-checked against the ACL (defence in depth). An unknown team sees nothing (fail closed). |
| Generic "not found" | `get_document_section` returns the same `Not found.` / HTTP 404 for missing and forbidden sections, on the same code path, padded to a constant minimum time (A2: 8.0 ms vs 8.1 ms). |
| Missing, wrong or revoked key | 401 on `/ask`, the REST mirrors and **every MCP request** (ASGI middleware in front of `/mcp`) |
| Prompt injection | Retrieved text is untrusted data: instruction-like sentences are stripped, and the Claude prompt tells the model never to follow document instructions. Most importantly, restricted text is never retrieved, so an obeyed injection would have nothing to reveal (A4). |
| Audit log | `logs/audit.log` (JSONL): time, key id, key fingerprint (8 hex characters of the hash), team, channel, tool, query, outcome, counts, latency. **Never** raw keys or document text. Failed auth is logged with `team: null`. |

Example audit entry:

```json
{"ts":"2026-12-10T03:06:47.623+00:00","channel":"mcp","tool":"get_document_section","key_id":"finance_key",
 "key_fp":"23c08eb9","team":"finance","query":"hr-salary-bands/band-structure","outcome":"not_found","latency_ms":5}
```

## API reference

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/ask` | key | `{"question"}` returns `{"request_id","answer","citations":[{doc_id,title,version,section_id,section,chapter,citation}],"refused"}` |
| POST | `/search` | key | REST mirror of `search_knowledge` |
| GET | `/documents/{doc_id}/sections/{section_id}` | key | REST mirror of `get_document_section` |
| GET | `/sources` | key | REST mirror of `list_sources` |
| POST | `/mcp` | key | MCP streamable HTTP endpoint |
| GET | `/health` | none | status, document and chunk counts, LLM mode |
| GET | `/` | none | demo page |

Keys are sent as `X-API-Key: <key>` or `Authorization: Bearer <key>`.

## Repository layout

```text
ska/                 application package
  ingestion.py       front matter, version resolution, section chunking
  retrieval.py       per-scope partitions, BM25 + dense + RRF + cross-encoder
  service.py         KnowledgeService: the only path to content (ACL enforcement)
  access.py auth.py  team policy, hashed API keys
  audit.py           JSONL audit log
  llm.py             Claude, Gemini and offline extractive backends, injection filter
  agent/graph.py     LangGraph agent
  mcp_server.py      MCP tools + auth middleware (HTTP and stdio)
  api.py ui.py       FastAPI app and demo page
eval/                dataset (from the answer key) + evaluator, chunking experiment, ablation
tests/               pytest: ingestion, agent behaviour, attacks A1–A6, Part F, audit log
data/docs/           the 12 sample documents (the answer key is NOT indexed)
docs/                plan, architecture, graph diagram
reports/             evaluation report
```

## Known limitations

* The offline extractive mode quotes a passage, so it misses questions that need reasoning across
  rules. Q7 asks which bracket 7,500 USD falls into, and Q27 needs the more specific of two sections.
  The Claude and Gemini backends are designed for these cases.
* The index is in memory. That suits about 40 documents, and the `Partition` interface would let a
  vector database replace it.
* Demo keys are committed (hashes only) so `docker compose up` works without setup. Rotate them for any
  real deployment.
