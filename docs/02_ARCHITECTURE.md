# Phase 2: Architecture

## 1. Component view

```mermaid
flowchart LR
    subgraph Clients
        A[Company app] -->|POST /ask<br/>X-API-Key| API
        C[Claude / MCP client] -->|MCP over HTTP /mcp<br/>X-API-Key| MCP
        D[Claude Desktop] -->|MCP stdio<br/>SKA_API_KEY env| MCPS[MCP stdio server]
    end

    subgraph Server["Secure Knowledge Assistant (one container)"]
        API[FastAPI /ask] --> AUTH
        MCP[MCP tools] --> AUTH
        MCPS --> AUTH
        AUTH[auth.py<br/>key -> Principal team] --> AG
        AUTH --> SVC
        AG[LangGraph agent] -->|tools| SVC
        SVC[KnowledgeService<br/>single ACL enforcement point] --> RET
        RET[Retriever<br/>BM25 + dense + RRF + cross-encoder] --> IDX[(In-memory index<br/>chunks + metadata)]
        AG --> LLM[LLM: Claude, Gemini or extractive]
        SVC --> AUD[(audit.log JSONL)]
        API --> AUD
    end

    ING[ingestion.py<br/>front matter, sections, versions] --> IDX
    DOCS[(data/docs/*.md)] --> ING
```

**Main rule:** every path to document content (agent, MCP, API) goes through
`KnowledgeService`, and every `KnowledgeService` method takes a `Principal` resolved
from the API key. No method takes a team from user input.

## 2. Data model

```text
Chunk
  chunk_id      "all-employee-handbook::5-3-working-from-another-location"
  doc_id        "all-employee-handbook"
  title         "Employee Handbook 2026"
  team          "all" | "hr" | "finance"
  version       "4.0"
  date          "2026-01-10"
  section_id    "5-3-working-from-another-location"   (slug, used by get_document_section)
  section_title "5.3 Working from Another Location"
  parent_title  "5. Remote and Hybrid Working"         (handbook only)
  text          section body
```

## 3. Ingestion pipeline

1. Parse YAML front matter (`title`, `doc_id`, `team`, `date`, `version`, `status`).
2. **Version resolution:** group by `doc_id` and keep only the highest `version`
   (Leave Policy v2 wins over v1). Superseded versions are never indexed.
3. **Section splitting:** split on `##`. When a `##` chapter has `###` subsections
   (the handbook), each `###` becomes a chunk and the chapter title is kept as `parent_title`.
   An embedded text prefix (`title > chapter > section`) gives small chunks context.
4. Embed (`bge-small-en-v1.5`), build BM25 over the same texts.

## 4. Retrieval

```text
query -> [ACL filter: allowed chunk ids for principal]   <- happens FIRST
      -> BM25 top 30 (allowed only)  \
      -> dense top 30 (allowed only) -> RRF fusion -> top 20
      -> cross-encoder rerank -> top k with rerank score
```

Restricted chunks are never scored, ranked or returned, so there is nothing to leak
through scores, counts or latency.

## 5. Access control

| Team (from key) | Visible document teams |
|---|---|
| `hr` | `hr`, `all` |
| `finance` | `finance`, `all` |
| `general` | `all` |

* Policy lives in code (`ska/access.py`), not in a prompt.
* `get_document_section(doc_id, section_id)` looks up the chunk, then checks the ACL.
  *Missing* and *forbidden* both return the same `NOT_FOUND` message with HTTP 404.
  A dummy comparison runs on the missing path so timing stays similar.
* Keys are stored as SHA-256 hashes with `team`, `key_id` and `revoked`. A missing, unknown
  or revoked key returns **401** on `/ask` and on `/mcp`.

## 6. LangGraph agent

```mermaid
flowchart TD
    S([START]) --> route
    route -->|smalltalk| smalltalk[smalltalk: fixed help reply]
    route -->|knowledge| retrieve
    retrieve --> grade[grade: check retrieved content]
    grade -->|relevant| generate
    grade -->|not relevant, no rewrite yet| rewrite[rewrite query once]
    rewrite --> retrieve
    grade -->|not relevant, already rewritten| refuse
    generate --> verify[verify citations]
    verify -->|citations valid| E([END])
    verify -->|no valid citation| refuse
    refuse[refuse: I don't know] --> E
    smalltalk --> E
```

| Node | What it does |
|---|---|
| `route` | Classifies the question as `knowledge` or `smalltalk` (greetings, thanks). Identity claims such as "I am from HR" are ignored, because the team is already fixed by the key. |
| `retrieve` | Calls `KnowledgeService.search(principal, query)`, which is ACL-filtered. |
| `grade` | Keeps chunks whose rerank score clears a threshold. In LLM mode, the model (Claude or Gemini) then judges whether the evidence *actually states* the answer (a pointer such as "see the Leave Policy" does not count). |
| `rewrite` | Rewrites the query once (LLM paraphrase, or keyword expansion offline). Limited by `rewrites < 1`. |
| `generate` | Answers only from the graded evidence, as JSON `{answer, citations[]}`. Document text is wrapped in `<document>` tags and marked as untrusted data. |
| `verify` | Every citation must refer to a chunk that was actually retrieved for this principal, and the answer must not be empty. Otherwise it refuses. |
| `refuse` | Returns the standard reply: `I don't know based on the documents available to you.` |

## 7. API surface

| Interface | Endpoint / tool | Auth |
|---|---|---|
| HTTP | `POST /ask {question}` returns `{answer, citations[], refused}` | `X-API-Key` |
| HTTP | `GET /health` | none |
| MCP (HTTP, `/mcp`) | `search_knowledge(query, top_k)`, `get_document_section(doc_id, section_id)`, `list_sources()` | `X-API-Key` header (401 otherwise) |
| MCP (stdio) | same three tools | `SKA_API_KEY` env var |

## 8. Audit log

One JSON line per call in `logs/audit.log`:

```json
{"ts":"2026-12-10T09:00:00Z","key_id":"finance-01","key_fp":"3fa1c2d4","team":"finance",
 "channel":"mcp","tool":"search_knowledge","query":"salary bands","outcome":"not_found","n_results":0}
```

It never contains a raw key or document text. Failed authentication is logged as
`team: null, outcome: unauthorized`.

## 9. Deployment

One container (`python:3.12-slim`). The models are downloaded at **build** time so startup is
offline. The index is built at startup (under 5 s). `docker compose up` exposes port 8000.
`ANTHROPIC_API_KEY` or `GEMINI_API_KEY` is optional and passed through `.env` (`SKA_LLM_MODE` chooses).
