import keyring
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from safecode_harness.api.app import create_app
from safecode_harness.config import AppConfig, GuardConfig, HITLConfig, LLMConfig


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self._d: dict[tuple[str, str], str] = {}

    def set_password(self, s: str, u: str, p: str) -> None:
        self._d[(s, u)] = p

    def get_password(self, s: str, u: str) -> str | None:
        return self._d.get((s, u))

    def delete_password(self, s: str, u: str) -> None:
        self._d.pop((s, u), None)


def _demo_config(tmp_path) -> AppConfig:
    return AppConfig(
        mode="demo",
        workspace=str(tmp_path),
        llm=LLMConfig(provider="mock"),
        hitl=HITLConfig(timeout_sec=1.0),
        guardrails=GuardConfig(deny_patterns=[], ask_patterns=[]),
        max_steps=5,
    )


def test_credentials_status(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    r = client.get("/api/credentials/status")
    assert r.status_code == 200
    assert r.json() == {"configured": False}


def test_create_session_with_mock(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    r = client.post(
        "/api/sessions",
        json={"task": "list files", "workspace": str(tmp_path), "use_real_llm": False},
    )
    assert r.status_code == 200
    body = r.json()
    assert "id" in body
    assert body["llm_mode"] == "mock"
    ev = client.get(f"/api/sessions/{body['id']}/events")
    assert ev.status_code == 200
    assert "events" in ev.json()


def test_llm_defaults_endpoint(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    cfg = _demo_config(tmp_path)
    cfg.llm.model = "deepseek-v4-flash"
    cfg.llm.base_url = "https://njusehub.info/v1"
    client = TestClient(create_app(cfg))
    r = client.get("/api/llm/defaults")
    assert r.status_code == 200
    assert r.json()["model"] == "deepseek-v4-flash"
    assert "njusehub" in r.json()["base_url"]


def test_real_llm_requires_key(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    r = client.post(
        "/api/sessions",
        json={
            "task": "hi",
            "workspace": str(tmp_path),
            "use_real_llm": True,
            "model": "deepseek-v4-flash",
        },
    )
    assert r.status_code == 400
    assert "API Key" in r.json()["detail"]


def test_hitl_endpoint_accepts_approve(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    app = create_app(_demo_config(tmp_path))
    client = TestClient(app)
    created = client.post(
        "/api/sessions", json={"task": "noop", "workspace": str(tmp_path)}
    ).json()
    sid = created["id"]
    # Seed a pending HITL request without waiting
    runtime = app.state.sessions[sid]
    runtime.loop.hitl._events["a1"] = __import__("asyncio").Event()
    from safecode_harness.models import HITLDecision, HITLStatus

    runtime.loop.hitl._decisions["a1"] = HITLDecision("a1", HITLStatus.PENDING)
    r = client.post(
        f"/api/sessions/{sid}/hitl/a1",
        json={"decision": "approve"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
