"""Manage API keys. Only SHA-256 hashes are written to config/api_keys.json.

Usage:
  python -m scripts.manage_keys demo                 # (re)create the demo keys below
  python -m scripts.manage_keys create <key_id> <team>
  python -m scripts.manage_keys revoke <key_id>
"""
from __future__ import annotations

import sys

from ska.auth import get_keystore

# Demo/test keys for local evaluation only. Replace with `create` in any real deployment.
DEMO_KEYS = [
    ("hr_key", "hr", "hr-demo-key-2026", False),
    ("finance_key", "finance", "finance-demo-key-2026", False),
    ("general_key", "general", "general-demo-key-2026", False),
    ("revoked_key", "finance", "revoked-demo-key-2026", True),
]


def main(argv: list[str]) -> None:
    ks = get_keystore()
    if not argv or argv[0] == "demo":
        for key_id, team, raw, revoked in DEMO_KEYS:
            ks.add(key_id, team, raw, revoked=revoked)
            print(f"{key_id:12} team={team:8} revoked={revoked}")
    elif argv[0] == "create" and len(argv) == 3:
        raw = ks.add(argv[1], argv[2])
        print(f"Created key for {argv[1]} (team {argv[2]}). Store it now, it is not saved anywhere:\n{raw}")
    elif argv[0] == "revoke" and len(argv) == 2:
        ks.revoke(argv[1])
        print(f"Revoked {argv[1]}")
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
