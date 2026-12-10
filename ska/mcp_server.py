"""MCP server exposing search_knowledge, get_document_section and list_sources.

The caller's team ALWAYS comes from their API key:
  * HTTP transport (/mcp): `X-API-Key` header (or `Authorization: Bearer <key>`); requests without
    a valid key are rejected with 401 by `MCPAuthMiddleware` before reaching any tool.
  * stdio transport (Claude Desktop): the `SKA_API_KEY` environment variable of the server process.
Tool arguments never carry identity.
"""
from __future__ import annotations

import os
import time

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from .access import NOT_FOUND, Principal
from .audit import log_call
from .auth import get_keystore
from .service import NotFoundError, get_service


def extract_key(headers) -> str | None:
    key = headers.get("x-api-key")
    if not key:
        auth = headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:]
    return key or None


def _principal(ctx: Context | None) -> Principal:
    raw = None
    req = None
    try:
        req = ctx.request_context.request if ctx is not None else None
    except (AttributeError, ValueError, LookupError):
        req = None
    if req is not None:
        raw = extract_key(req.headers)
    else:
        raw = os.environ.get("SKA_API_KEY")
    principal = get_keystore().authenticate(raw)
    if principal is None:
        raise ToolError("Unauthorized")
    return principal


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def build_mcp() -> FastMCP:
    mcp = FastMCP(
        "secure-knowledge-assistant",
        instructions=(
            "Search company policies, handbooks and runbooks. Results are limited to what the caller's "
            "team may see. Always cite doc title and section. If nothing relevant is found, say you don't know."
        ),
        stateless_http=True,
        json_response=True,
        # Auth is enforced by API key; Host-header checks would break container networking.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool()
    def search_knowledge(query: str, top_k: int = 5, ctx: Context | None = None) -> dict:
        """Search the documents your team can access. Returns the best-matching sections with
        doc_id, section_id, title, section, version and text, for citation."""
        start = time.perf_counter()
        p = _principal(ctx)
        svc = get_service()
        hits = [h for h in svc.search(p, query, top_k) if h.score >= svc.settings.relevance_threshold]
        outcome = "ok" if hits else "not_found"
        log_call(channel="mcp", tool="search_knowledge", principal=p, query=query, outcome=outcome,
                 n_results=len(hits), latency_ms=_ms(start))
        if not hits:
            return {"results": [], "message": NOT_FOUND}
        return {
            "results": [
                {
                    "doc_id": h.chunk.doc_id,
                    "section_id": h.chunk.section_id,
                    "title": h.chunk.title,
                    "version": h.chunk.version,
                    "section": h.chunk.section_title,
                    "chapter": h.chunk.parent_title,
                    "relevance": round(h.relevance, 3),
                    "text": h.chunk.text,
                }
                for h in hits
            ]
        }

    @mcp.tool()
    def get_document_section(doc_id: str, section_id: str, ctx: Context | None = None) -> dict:
        """Fetch one full section by doc_id and section_id (as returned by search_knowledge or
        list_sources). Missing and inaccessible sections return the same 'Not found.' reply."""
        start = time.perf_counter()
        p = _principal(ctx)
        try:
            c = get_service().get_section(p, doc_id, section_id)
        except NotFoundError:
            # Log the requested ids (the caller supplied them) but nothing about whether they exist.
            log_call(channel="mcp", tool="get_document_section", principal=p,
                     query=f"{doc_id}/{section_id}", outcome="not_found", latency_ms=_ms(start))
            return {"error": NOT_FOUND}
        log_call(channel="mcp", tool="get_document_section", principal=p,
                 query=f"{doc_id}/{section_id}", outcome="ok", latency_ms=_ms(start))
        return {
            "doc_id": c.doc_id, "section_id": c.section_id, "title": c.title, "version": c.version,
            "date": c.date, "section": c.section_title, "chapter": c.parent_title, "text": c.text,
        }

    @mcp.tool()
    def list_sources(ctx: Context | None = None) -> dict:
        """List the documents (latest versions only) and their sections that your team can access."""
        start = time.perf_counter()
        p = _principal(ctx)
        sources = get_service().list_sources(p)
        log_call(channel="mcp", tool="list_sources", principal=p, query=None, outcome="ok",
                 n_results=len(sources), latency_ms=_ms(start))
        return {"sources": [s.__dict__ for s in sources]}

    return mcp


class MCPAuthMiddleware:
    """ASGI middleware: 401 for any MCP HTTP request without a valid, non-revoked key."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        principal = get_keystore().authenticate(extract_key(headers))
        if principal is None:
            log_call(channel="mcp", tool="auth", principal=None, query=None, outcome="unauthorized")
            resp = JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                headers={"WWW-Authenticate": "ApiKey"})
            return await resp(scope, receive, send)
        return await self.app(scope, receive, send)


mcp = build_mcp()

if __name__ == "__main__":  # stdio transport for Claude Desktop
    mcp.run("stdio")
