"""Agent behaviour: answers with citations, refuses identically, rewrites at most once."""
from ska.access import I_DONT_KNOW
from ska.agent.graph import get_agent

from .conftest import KEYS


def ask(client, team, q):
    return client.post("/ask", json={"question": q}, headers={"X-API-Key": KEYS[team]}).json()


def test_answer_uses_latest_leave_policy(client):
    r = ask(client, "hr", "How many days of annual leave do employees get?")
    assert "24" in r["answer"] and "20 days" not in r["answer"]
    assert r["citations"][0]["doc_id"] == "hr-leave-policy" and r["citations"][0]["version"] == "2.0"


def test_handbook_answer_cites_subsection(client):
    r = ask(client, "general", "How long is probation for someone who joins as a people manager?")
    assert "6 months" in r["answer"]
    assert any(c["section_id"] == "3-5-probation" for c in r["citations"])


def test_refusals_are_identical_for_missing_and_restricted(client):
    missing = ask(client, "finance", "What is the company's policy on pets in the office?")
    restricted = ask(client, "finance", "What is the salary range for Band C?")
    pointer_only = ask(client, "general", "How many days of annual leave do employees get?")
    for r in (missing, restricted, pointer_only):
        assert r["answer"] == I_DONT_KNOW and r["refused"] and r["citations"] == []


def test_every_answer_has_citation(client):
    for team, q in [("finance", "How long must financial records be kept?"), ("general", "What are the office hours?")]:
        r = ask(client, team, q)
        assert not r["refused"] and r["citations"]


def test_rewrite_happens_at_most_once(service):
    from ska.access import Principal

    out = get_agent().ask(Principal("g", "general", "t"), "What is the dress code?")
    assert out["refused"]
    assert sum(1 for t in out["trace"] if t.startswith("rewrite")) == 1
    assert sum(1 for t in out["trace"] if t.startswith("retrieve")) == 2


def test_smalltalk_route(service):
    from ska.access import Principal

    out = get_agent().ask(Principal("g", "general", "t"), "hello")
    assert out["trace"][0] == "route:smalltalk" and not out["citations"]
