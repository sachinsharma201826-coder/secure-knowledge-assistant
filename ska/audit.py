"""Audit log: one JSON line per call. Never stores raw keys or document text."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

from .access import Principal
from .config import get_settings

_lock = threading.Lock()
_MAX_QUERY = 500


def log_call(
    *,
    channel: str,
    tool: str,
    principal: Principal | None,
    query: str | None,
    outcome: str,
    **extra: object,
) -> None:
    """Record a call. `extra` must only hold metadata (counts, ids the caller may see, latency)."""
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "channel": channel,
        "tool": tool,
        "key_id": principal.key_id if principal else None,
        "key_fp": principal.key_fp if principal else None,
        "team": principal.team if principal else None,
        "query": (query or "")[:_MAX_QUERY],
        "outcome": outcome,
        **extra,
    }
    path = get_settings().audit_log
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _lock, path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
