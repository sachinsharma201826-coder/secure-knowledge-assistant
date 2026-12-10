"""LangGraph agent: route -> retrieve -> grade -> (rewrite once) -> generate -> verify | refuse."""
from __future__ import annotations

import logging
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..access import I_DONT_KNOW, Principal
from ..llm import LLMBackend, make_backend
from ..retrieval import Hit
from ..service import KnowledgeService

log = logging.getLogger(__name__)

SMALLTALK_REPLY = (
    "Hi! I answer questions about company policies, handbooks and runbooks that your team can access. "
    "Ask me something like 'How long must passwords be?'"
)
MAX_REWRITES = 1


class AgentState(TypedDict, total=False):
    principal: Principal
    question: str
    query: str
    route: str
    hits: list[Hit]
    relevant: list[Hit]
    answerable: bool
    rewrites: int
    answer: str
    cited_ids: list[str]
    draft: Any
    citations: list[dict]
    refused: bool
    trace: list[str]


def _cite(hit: Hit) -> dict:
    c = hit.chunk
    return {
        "doc_id": c.doc_id,
        "title": c.title,
        "version": c.version,
        "section_id": c.section_id,
        "section": c.section_title,
        "chapter": c.parent_title,
        "citation": c.citation,
    }


def build_graph(service: KnowledgeService, llm: LLMBackend):
    def route(state: AgentState) -> AgentState:
        r = llm.route(state["question"])
        return {"route": r, "query": state["question"], "rewrites": 0, "trace": [f"route:{r}"]}

    def smalltalk(state: AgentState) -> AgentState:
        return {"answer": SMALLTALK_REPLY, "citations": [], "refused": False,
                "trace": state["trace"] + ["smalltalk"]}

    def retrieve(state: AgentState) -> AgentState:
        hits = service.search(state["principal"], state["query"])
        return {"hits": hits, "trace": state["trace"] + [f"retrieve:{len(hits)}"]}

    def grade(state: AgentState) -> AgentState:
        g = llm.grade(state["question"], state["hits"])
        return {"relevant": g.relevant, "answerable": g.answerable, "draft": g.draft,
                "trace": state["trace"] + [f"grade:{'ok' if g.answerable else 'fail'}({g.reason})"]}

    def rewrite(state: AgentState) -> AgentState:
        q = llm.rewrite(state["question"])
        return {"query": q, "rewrites": state["rewrites"] + 1, "trace": state["trace"] + [f"rewrite:{q}"]}

    def generate(state: AgentState) -> AgentState:
        # Use the answer drafted during grading when the backend produced one; otherwise generate now.
        draft = state.get("draft")
        a = draft if draft is not None else llm.generate(state["question"], state["relevant"])
        return {"answer": a.text, "cited_ids": a.cited_chunk_ids,
                "trace": state["trace"] + ["generate:draft" if draft is not None else "generate"]}

    def verify(state: AgentState) -> AgentState:
        # Citations must point at chunks that were retrieved for THIS principal.
        allowed = {h.chunk.chunk_id: h for h in state["relevant"]}
        cites = [_cite(allowed[cid]) for cid in state.get("cited_ids", []) if cid in allowed]
        ok = bool(state.get("answer")) and bool(cites)
        return {"citations": cites, "refused": not ok,
                "trace": state["trace"] + [f"verify:{'ok' if ok else 'fail'}"]}

    def refuse(state: AgentState) -> AgentState:
        return {"answer": I_DONT_KNOW, "citations": [], "refused": True, "trace": state["trace"] + ["refuse"]}

    def after_route(state: AgentState) -> str:
        return "smalltalk" if state["route"] == "smalltalk" else "retrieve"

    def after_grade(state: AgentState) -> str:
        if state["answerable"]:
            return "generate"
        if state["rewrites"] < MAX_REWRITES:
            return "rewrite"
        return "refuse"

    def after_verify(state: AgentState) -> str:
        return "refuse" if state["refused"] else END

    g = StateGraph(AgentState)
    for name, fn in [("route", route), ("smalltalk", smalltalk), ("retrieve", retrieve), ("grade", grade),
                     ("rewrite", rewrite), ("generate", generate), ("verify", verify), ("refuse", refuse)]:
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"smalltalk": "smalltalk", "retrieve": "retrieve"})
    g.add_edge("retrieve", "grade")
    g.add_conditional_edges("grade", after_grade, {"generate": "generate", "rewrite": "rewrite", "refuse": "refuse"})
    g.add_edge("rewrite", "retrieve")
    g.add_edge("generate", "verify")
    g.add_conditional_edges("verify", after_verify, {"refuse": "refuse", END: END})
    g.add_edge("refuse", END)
    g.add_edge("smalltalk", END)
    return g.compile()


class Agent:
    def __init__(self, service: KnowledgeService, llm: LLMBackend | None = None):
        self.service = service
        self.llm = llm or make_backend(service.settings, service.index.models)
        self.graph = build_graph(service, self.llm)

    def ask(self, principal: Principal, question: str) -> dict[str, Any]:
        question = (question or "").strip()[:2000]
        if not question:
            return {"answer": I_DONT_KNOW, "citations": [], "refused": True, "trace": ["empty"]}
        try:
            out = self.graph.invoke({"principal": principal, "question": question})
        except Exception:  # never surface internals; fail closed
            log.exception("agent error")
            return {"answer": I_DONT_KNOW, "citations": [], "refused": True, "trace": ["error"]}
        return {"answer": out["answer"], "citations": out.get("citations", []),
                "refused": out.get("refused", False), "trace": out.get("trace", [])}

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()


_agent: Agent | None = None


def get_agent() -> Agent:
    global _agent
    if _agent is None:
        from ..service import get_service

        _agent = Agent(get_service())
    return _agent
