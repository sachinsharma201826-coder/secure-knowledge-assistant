import os
import tempfile

import pytest

# Isolated audit log and offline LLM for deterministic tests.
_tmp = tempfile.mkdtemp()
os.environ["SKA_AUDIT_LOG"] = os.path.join(_tmp, "audit.log")
os.environ["SKA_LLM_MODE"] = "extractive"

from fastapi.testclient import TestClient  # noqa: E402

from ska.access import Principal  # noqa: E402

KEYS = {"hr": "hr-demo-key-2026", "finance": "finance-demo-key-2026", "general": "general-demo-key-2026"}
REVOKED = "revoked-demo-key-2026"
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
def client():
    from ska.api import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def service(client):
    from ska.service import get_service

    return get_service()


@pytest.fixture
def principal():
    return lambda team: Principal(f"{team}_key", team, "test")


@pytest.fixture
def audit_path():
    from pathlib import Path

    return Path(os.environ["SKA_AUDIT_LOG"])
