"""Check that the configured LLM key works, without printing the key.

    python -m scripts.check_llm            # checks the backend SKA_LLM_MODE / auto would pick
    python -m scripts.check_llm --models   # Gemini only: list models your key can use
"""
from __future__ import annotations

import sys

from ska.config import get_settings
from ska.llm import REWRITE_SCHEMA, ClaudeBackend, GeminiBackend, LLMUnavailable, select_mode


def main(argv: list[str]) -> int:
    s = get_settings()
    mode = select_mode(s)
    print(f"Selected backend: {mode}")
    if mode == "extractive":
        print("No LLM key found (ANTHROPIC_API_KEY / GEMINI_API_KEY); running offline. Nothing to check.")
        return 0
    if mode == "gemini" and "--models" in argv:
        backend = GeminiBackend(s)
        names = [m.name for m in backend.client.models.list()
                 if "generateContent" in (getattr(m, "supported_actions", None) or [])]
        print("Models available to this key:\n  " + "\n  ".join(sorted(names)))
        return 0
    backend = ClaudeBackend(s) if mode == "claude" else GeminiBackend(s)
    try:
        out = backend._json("Rewrite as a search query. Question: how long must passwords be?", REWRITE_SCHEMA)
    except LLMUnavailable as exc:
        print(f"FAILED: {exc}. Check the key, and the model name ({backend.model}).")
        return 1
    print(f"OK: {backend.model} returned structured JSON: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
