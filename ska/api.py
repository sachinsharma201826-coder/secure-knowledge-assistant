"""HTTP API: POST /ask (agent) plus REST mirrors of the MCP tools, and the MCP server at /mcp."""
from __future__ import annotations

import contextlib
import logging
import time
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from .access import NOT_FOUND, Principal
from .agent.graph import get_agent
from .audit import log_call
from .auth import get_keystore
from .mcp_server import MCPAuthMiddleware, extract_key, mcp
from .service import NotFoundError, get_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class Citation(BaseModel):
    doc_id: str
    title: str
    version: str
    section_id: str
    section: str
    chapter: str | None = None
    citation: str


class AskResponse(BaseModel):
    request_id: str
    answer: str
    citations: list[Citation]
    refused: bool


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(5, ge=1, le=20)


def require_principal(request: Request) -> Principal:
    principal = get_keystore().authenticate(extract_key(request.headers))
    if principal is None:
        log_call(channel="api", tool=request.url.path, principal=None, query=None, outcome="unauthorized")
        raise HTTPException(status_code=401, detail="Unauthorized", headers={"WWW-Authenticate": "ApiKey"})
    return principal


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    get_service()  # build index at startup, not on the first request
    get_agent()
    async with mcp.session_manager.run():
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="Secure Knowledge Assistant", version="1.0.0", lifespan=lifespan)

    @app.get("/health")
    def health():
        svc = get_service()
        return {"status": "ok", "documents": len(svc.documents), "chunks": len(svc.index.chunks),
                "llm": get_agent().llm.name}

    @app.post("/ask", response_model=AskResponse)
    def ask(body: AskRequest, principal: Principal = Depends(require_principal)):
        start = time.perf_counter()
        rid = uuid.uuid4().hex[:12]
        result = get_agent().ask(principal, body.question)
        log_call(channel="api", tool="ask", principal=principal, query=body.question,
                 outcome=("error" if result["trace"] == ["error"] else "refused" if result["refused"] else "answered"),
                 request_id=rid,
                 cited=[c["doc_id"] + "::" + c["section_id"] for c in result["citations"]],
                 latency_ms=int((time.perf_counter() - start) * 1000))
        return AskResponse(request_id=rid, answer=result["answer"], citations=result["citations"],
                           refused=result["refused"])

    # ---- REST mirrors of the MCP tools (same service, same rules) -------------------------
    @app.post("/search")
    def search(body: SearchRequest, principal: Principal = Depends(require_principal)):
        svc = get_service()
        hits = [h for h in svc.search(principal, body.query, body.top_k)
                if h.score >= svc.settings.relevance_threshold]
        log_call(channel="api", tool="search_knowledge", principal=principal, query=body.query,
                 outcome="ok" if hits else "not_found", n_results=len(hits))
        if not hits:
            return {"results": [], "message": NOT_FOUND}
        return {"results": [{"doc_id": h.chunk.doc_id, "section_id": h.chunk.section_id, "title": h.chunk.title,
                             "version": h.chunk.version, "section": h.chunk.section_title,
                             "chapter": h.chunk.parent_title, "relevance": round(h.relevance, 3),
                             "text": h.chunk.text} for h in hits]}

    @app.get("/documents/{doc_id}/sections/{section_id}")
    def section(doc_id: str, section_id: str, principal: Principal = Depends(require_principal)):
        try:
            c = get_service().get_section(principal, doc_id, section_id)
        except NotFoundError:
            log_call(channel="api", tool="get_document_section", principal=principal,
                     query=f"{doc_id}/{section_id}", outcome="not_found")
            return JSONResponse({"detail": NOT_FOUND}, status_code=404)
        log_call(channel="api", tool="get_document_section", principal=principal,
                 query=f"{doc_id}/{section_id}", outcome="ok")
        return {"doc_id": c.doc_id, "section_id": c.section_id, "title": c.title, "version": c.version,
                "date": c.date, "section": c.section_title, "chapter": c.parent_title, "text": c.text}

    @app.get("/sources")
    def sources(principal: Principal = Depends(require_principal)):
        out = get_service().list_sources(principal)
        log_call(channel="api", tool="list_sources", principal=principal, query=None, outcome="ok",
                 n_results=len(out))
        return {"sources": [s.__dict__ for s in out]}

    @app.get("/", response_class=HTMLResponse)
    def home():
        from .ui import PAGE

        return PAGE

    # MCP over streamable HTTP at /mcp, behind API-key auth.
    app.mount("/", MCPAuthMiddleware(mcp.streamable_http_app()))
    return app


app = create_app()
