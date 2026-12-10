"""API-key authentication. Keys are stored only as SHA-256 hashes."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from pathlib import Path

from .access import TEAM_POLICY, Principal
from .config import get_settings


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class KeyStore:
    def __init__(self, path: Path):
        self.path = path
        self._entries: list[dict] = []
        self.reload()

    def reload(self) -> None:
        if self.path.exists():
            self._entries = json.loads(self.path.read_text())["keys"]
        else:
            self._entries = []

    def authenticate(self, raw_key: str | None) -> Principal | None:
        """Return the Principal for a valid, non-revoked key, else None."""
        if not raw_key:
            return None
        digest = hash_key(raw_key.strip())
        match = None
        # Compare against every entry in constant time (no early exit).
        for entry in self._entries:
            if hmac.compare_digest(entry["key_hash"], digest):
                match = entry
        if match is None or match.get("revoked", False):
            return None
        if match["team"] not in TEAM_POLICY:
            return None
        return Principal(key_id=match["key_id"], team=match["team"], key_fp=digest[:8])

    # --- admin helpers -------------------------------------------------
    def add(self, key_id: str, team: str, raw_key: str | None = None, revoked: bool = False) -> str:
        if team not in TEAM_POLICY:
            raise ValueError(f"unknown team {team!r}")
        raw_key = raw_key or f"ska_{secrets.token_urlsafe(24)}"
        self._entries = [e for e in self._entries if e["key_id"] != key_id]
        self._entries.append(
            {"key_id": key_id, "team": team, "key_hash": hash_key(raw_key), "revoked": revoked}
        )
        self._save()
        return raw_key

    def revoke(self, key_id: str) -> None:
        for e in self._entries:
            if e["key_id"] == key_id:
                e["revoked"] = True
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"keys": self._entries}, indent=2) + "\n")


_store: KeyStore | None = None


def get_keystore() -> KeyStore:
    global _store
    if _store is None:
        _store = KeyStore(get_settings().keys_file)
    return _store
