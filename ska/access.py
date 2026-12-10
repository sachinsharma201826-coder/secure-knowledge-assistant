"""Access-control policy. Enforced in code, never delegated to a prompt."""
from __future__ import annotations

from dataclasses import dataclass

# Which document `team` tags each caller team may read.
TEAM_POLICY: dict[str, frozenset[str]] = {
    "hr": frozenset({"hr", "all"}),
    "finance": frozenset({"finance", "all"}),
    "general": frozenset({"all"}),
}

# The one reply used for "missing" AND "restricted" content, so existence is never revealed.
NOT_FOUND = "Not found."
I_DONT_KNOW = "I don't know based on the documents available to you."


@dataclass(frozen=True)
class Principal:
    """The authenticated caller. Built only from a verified API key."""

    key_id: str
    team: str
    key_fp: str  # short fingerprint of the key hash, safe to log

    @property
    def allowed_teams(self) -> frozenset[str]:
        # Unknown teams get nothing (fail closed).
        return TEAM_POLICY.get(self.team, frozenset())

    def can_read(self, doc_team: str) -> bool:
        return doc_team in self.allowed_teams
