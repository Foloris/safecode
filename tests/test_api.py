import time
from pathlib import Path

import keyring
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from safecode_harness.api.app import create_app
from safecode_harness.config import AppConfig, GuardConfig, HITLConfig, LLMConfig
from safecode_harness.llm.port import FinalText, Message, ToolSpec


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


def _local_config(tmp_path) -> AppConfig:
    return AppConfig(
        mode="local",
        workspace=str(tmp_path),
        data_dir=str(tmp_path / "safecode-data"),
        llm=LLMConfig(provider="mock"),
        hitl=HITLConfig(timeout_sec=1.0),
        guardrails=GuardConfig(deny_patterns=[], ask_patterns=[]),
        max_steps=5,
    )


def _demo_config(tmp_path) -> AppConfig:
    return AppConfig(
        mode="demo",
        workspace=str(tmp_path),
        data_dir=str(tmp_path / "safecode-data"),
        llm=LLMConfig(provider="mock"),
        hitl=HITLConfig(timeout_sec=1.0),
        guardrails=GuardConfig(deny_patterns=[], ask_patterns=[]),
        max_steps=5,
    )


def _register(client: TestClient, username: str = "alice", password: str = "pass1234") -> dict:
    r = client.post(
        "/api/auth/register",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_default_demo_account(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    login = client.post(
        "/api/auth/login",
        json={"username": "demo", "password": "demo1234"},
    )
    assert login.status_code == 200
    assert login.json()["username"] == "demo"
    assert login.json()["token"]
    h = _headers(login.json()["token"])
    ver = client.get("/api/version")
    assert ver.status_code == 200
    assert "cred" in ver.json()["version"]
    st = client.get("/api/credentials/status", headers=h)
    assert st.status_code == 200
    assert st.json() == {"configured": False}
    saved = client.post(
        "/api/credentials",
        headers=h,
        json={"api_key": "demo-user-key"},
    )
    assert saved.status_code == 200
    assert client.get("/api/credentials/status", headers=h).json() == {"configured": True}


def test_workspace_list_and_shell(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    h = _headers(token)
    (tmp_path / "hello.txt").write_text("hi\n", encoding="utf-8")
    listed = client.get("/api/workspace/list", params={"path": "."}, headers=h)
    assert listed.status_code == 200
    names = [e["name"] for e in listed.json()["entries"]]
    assert "hello.txt" in names

    file_r = client.get("/api/workspace/file", params={"path": "hello.txt"}, headers=h)
    assert file_r.status_code == 200
    assert "hi" in file_r.json()["content"]

    shell = client.post("/api/workspace/shell", json={"command": "echo ok"}, headers=h)
    assert shell.status_code == 200
    assert "ok" in shell.json()["output"] or "exit_code" in shell.json()["output"]


def test_api_config_endpoint(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_local_config(tmp_path)))
    r = client.get("/api/config")
    assert r.status_code == 200
    data = r.json()
    assert data["mode"] == "local"
    assert data["workspace_editable"] is True
    assert Path(data["workspace"]).resolve() == tmp_path.resolve()
    assert data["suggested_roots"]


def test_local_workspace_override_on_list(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    other = tmp_path / "other"
    other.mkdir()
    (other / "local.txt").write_text("local", encoding="utf-8")
    client = TestClient(create_app(_local_config(tmp_path)))
    listed = client.get("/api/workspace/list", params={"path": ".", "workspace": str(other)})
    assert listed.status_code == 200
    names = [e["name"] for e in listed.json()["entries"]]
    assert "local.txt" in names


def test_demo_mode_ignores_workspace_override(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    other = tmp_path / "other"
    other.mkdir()
    (other / "secret.txt").write_text("secret", encoding="utf-8")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "demo.txt").write_text("demo", encoding="utf-8")
    cfg = _demo_config(sandbox)
    client = TestClient(create_app(cfg))
    listed = client.get(
        "/api/workspace/list",
        params={"path": ".", "workspace": str(other)},
    )
    assert listed.status_code == 200
    names = [e["name"] for e in listed.json()["entries"]]
    assert "demo.txt" in names
    assert "secret.txt" not in names
    created = client.post(
        "/api/sessions",
        json={"task": "x", "workspace": str(other), "use_real_llm": False},
    )
    assert created.status_code == 200
    sid = created.json()["id"]
    runtime_ws = Path(client.app.state.sessions[sid].session.workspace).resolve()
    assert runtime_ws == sandbox.resolve()


def test_credentials_status(tmp_path, monkeypatch):
    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    monkeypatch.delenv("SAFECODE_USE_KEYRING", raising=False)
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    r = client.get("/api/credentials/status", headers=_headers(token))
    assert r.status_code == 200
    assert r.json() == {"configured": False}


def test_guest_demo_without_token(tmp_path):
    """No Bearer token → shared demo guest (login screen removed for demos)."""
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    listed = client.get("/api/sessions")
    assert listed.status_code == 200
    assert listed.json()["sessions"] == []
    created = client.post(
        "/api/sessions",
        json={"task": "x", "workspace": str(tmp_path), "use_real_llm": False},
    )
    assert created.status_code == 200
    assert "id" in created.json()


def test_list_sessions(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    h = _headers(token)
    r = client.get("/api/sessions", headers=h)
    assert r.status_code == 200
    assert r.json()["sessions"] == []

    created = client.post(
        "/api/sessions",
        headers=h,
        json={"task": "list files", "workspace": str(tmp_path), "use_real_llm": False},
    ).json()
    listed = client.get("/api/sessions", headers=h).json()["sessions"]
    assert len(listed) == 1
    assert listed[0]["id"] == created["id"]
    assert listed[0]["task"] == "list files"
    assert listed[0]["title"]
    assert listed[0]["llm_mode"] == "mock"


def test_session_isolation_and_delete(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    alice = _register(client, "alice", "pass1234")
    bob = _register(client, "bob", "pass1234")
    created = client.post(
        "/api/sessions",
        headers=_headers(alice["token"]),
        json={"task": "alice task", "workspace": str(tmp_path), "use_real_llm": False},
    ).json()
    sid = created["id"]

    bob_list = client.get("/api/sessions", headers=_headers(bob["token"])).json()["sessions"]
    assert bob_list == []
    assert (
        client.get(
            f"/api/sessions/{sid}/events", headers=_headers(bob["token"])
        ).status_code
        == 404
    )

    deleted = client.delete(
        f"/api/sessions/{sid}", headers=_headers(alice["token"])
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert (
        client.get("/api/sessions", headers=_headers(alice["token"])).json()["sessions"]
        == []
    )


def test_persist_across_app_restart(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    cfg = _demo_config(tmp_path)
    app1 = create_app(cfg)
    with TestClient(app1) as client:
        token = _register(client)["token"]
        h = _headers(token)
        created = client.post(
            "/api/sessions",
            headers=h,
            json={"task": "persist me", "workspace": str(tmp_path), "use_real_llm": False},
        ).json()
        sid = created["id"]
        data = _wait_status(client, sid, {"done", "failed"}, headers=h)
        assert data["status"] == "done"
        assert any(e["type"] == "user_message" for e in data["events"])

    app2 = create_app(cfg)
    with TestClient(app2) as client2:
        login = client2.post(
            "/api/auth/login",
            json={"username": "alice", "password": "pass1234"},
        )
        assert login.status_code == 200
        h2 = _headers(login.json()["token"])
        listed = client2.get("/api/sessions", headers=h2).json()["sessions"]
        assert len(listed) == 1
        assert listed[0]["id"] == sid
        events = client2.get(f"/api/sessions/{sid}/events", headers=h2).json()
        assert events["status"] in {"done", "cancelled"}
        assert any(e["type"] == "user_message" for e in events["events"])
        assert any(e["type"] == "done" for e in events["events"])


def _wait_status(
    client: TestClient,
    sid: str,
    want: set[str],
    timeout: float = 3.0,
    headers: dict | None = None,
):
    deadline = time.time() + timeout
    data = {}
    while time.time() < deadline:
        data = client.get(f"/api/sessions/{sid}/events", headers=headers or {}).json()
        if data.get("status") in want:
            return data
        time.sleep(0.05)
    return data


def test_create_session_with_mock(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    app = create_app(_demo_config(tmp_path))
    with TestClient(app) as client:
        token = _register(client)["token"]
        h = _headers(token)
        r = client.post(
            "/api/sessions",
            headers=h,
            json={"task": "list files", "workspace": str(tmp_path), "use_real_llm": False},
        )
        assert r.status_code == 200
        body = r.json()
        assert "id" in body
        assert body["llm_mode"] == "mock"
        assert body["title"]
        data = _wait_status(client, body["id"], {"done", "failed"}, headers=h)
        assert data["status"] == "done"
        assert any(e["type"] == "user_message" for e in data["events"])


def test_make_session_title_prefers_quoted():
    from safecode_harness.api.app import make_session_title

    assert "最长递增路径" in make_session_title(
        "在工作区实现「最长递增路径」并自测"
    )
    assert make_session_title("list files") == "list files"


def test_follow_up_message_same_session(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    app = create_app(_demo_config(tmp_path))
    with TestClient(app) as client:
        token = _register(client)["token"]
        h = _headers(token)
        created = client.post(
            "/api/sessions",
            headers=h,
            json={"task": "list files", "workspace": str(tmp_path), "use_real_llm": False},
        ).json()
        sid = created["id"]
        data = _wait_status(client, sid, {"done", "failed"}, headers=h)
        assert data["status"] == "done"

        runtime = app.state.sessions[sid]
        runtime.loop.llm._script.append(FinalText("follow-up ok"))

        r = client.post(
            f"/api/sessions/{sid}/messages",
            headers=h,
            json={"message": "请再简要说明结果"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "running"

        data = _wait_status(client, sid, {"done", "failed"}, headers=h)
        assert data["status"] == "done"
        user_msgs = [e for e in data["events"] if e["type"] == "user_message"]
        assert len(user_msgs) >= 2
        assert any("简要说明" in (e["payload"].get("content") or "") for e in user_msgs)
        assert any(
            e["type"] == "done" and "follow-up" in (e["payload"].get("content") or "")
            for e in data["events"]
        )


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


def test_real_llm_requires_key(tmp_path, monkeypatch):
    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    monkeypatch.delenv("SAFECODE_USE_KEYRING", raising=False)
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    r = client.post(
        "/api/sessions",
        headers=_headers(token),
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
    token = _register(client)["token"]
    h = _headers(token)
    created = client.post(
        "/api/sessions",
        headers=h,
        json={"task": "noop", "workspace": str(tmp_path)},
    ).json()
    sid = created["id"]
    runtime = app.state.sessions[sid]
    runtime.loop.hitl._events["a1"] = __import__("asyncio").Event()
    from safecode_harness.models import HITLDecision, HITLStatus

    runtime.loop.hitl._decisions["a1"] = HITLDecision("a1", HITLStatus.PENDING)
    r = client.post(
        f"/api/sessions/{sid}/hitl/a1",
        headers=h,
        json={"decision": "approve"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "approved"


def _hitl_config(tmp_path) -> AppConfig:
    return AppConfig(
        mode="demo",
        workspace=str(tmp_path),
        data_dir=str(tmp_path / "safecode-data"),
        llm=LLMConfig(provider="mock"),
        hitl=HITLConfig(timeout_sec=5.0),
        guardrails=GuardConfig(deny_patterns=[], ask_patterns=[r"rm\s+-rf"]),
        max_steps=5,
    )


def _hitl_records(client: TestClient, sid: str, headers: dict) -> list[dict]:
    r = client.get(f"/api/sessions/{sid}/hitl", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["decisions"]


def _wait_hitl_record(
    client: TestClient,
    sid: str,
    action_id: str,
    headers: dict,
    timeout: float = 3.0,
) -> dict:
    deadline = time.time() + timeout
    records: list[dict] = []
    while time.time() < deadline:
        records = _hitl_records(client, sid, headers)
        for rec in records:
            if rec["action_id"] == action_id:
                return rec
        time.sleep(0.03)
    raise AssertionError(f"hitl record {action_id} not found: {records}")


def _start_hitl_session(client: TestClient, app, headers: dict, tmp_path, action_id="h1") -> str:
    from safecode_harness.llm.mock import MockLLM
    from safecode_harness.llm.port import FinalText, ToolCall
    from safecode_harness.models import Action

    created = client.post(
        "/api/sessions",
        headers=headers,
        json={"task": "clean build", "workspace": str(tmp_path)},
    )
    assert created.status_code == 200, created.text
    sid = created.json()["id"]
    runtime = app.state.sessions[sid]
    runtime.loop.llm = MockLLM(
        [
            ToolCall(Action(action_id, "run_shell", {"command": "rm -rf build"})),
            FinalText("cleaned"),
        ]
    )
    return sid


def test_hitl_decision_persisted_and_listed(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    app = create_app(_hitl_config(tmp_path))
    with TestClient(app) as client:
        token = _register(client)["token"]
        h = _headers(token)
        sid = _start_hitl_session(client, app, h, tmp_path)

        data = _wait_status(client, sid, {"waiting_hitl"}, headers=h)
        assert data["status"] == "waiting_hitl"

        pending = _wait_hitl_record(client, sid, "h1", h)
        assert pending["tool"] == "run_shell"
        assert pending["args"] == {"command": "rm -rf build"}
        assert pending["status"] == "pending"
        assert pending["decided_by"] == ""
        assert pending["decided_at"] is None

        r = client.post(
            f"/api/sessions/{sid}/hitl/h1",
            headers=h,
            json={"decision": "approve"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "approved"

        data = _wait_status(client, sid, {"done", "failed"}, headers=h, timeout=5.0)
        assert data["status"] == "done"

        records = _hitl_records(client, sid, h)
        assert len(records) == 1
        rec = records[0]
        assert rec["action_id"] == "h1"
        assert rec["status"] == "approved"
        assert rec["decided_by"] == "alice"
        assert rec["decided_at"]


def test_hitl_pending_and_timeout_persisted(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    cfg = _hitl_config(tmp_path)
    cfg.hitl = HITLConfig(timeout_sec=0.25)
    app = create_app(cfg)
    with TestClient(app) as client:
        token = _register(client)["token"]
        h = _headers(token)
        sid = _start_hitl_session(client, app, h, tmp_path, action_id="t1")

        data = _wait_status(client, sid, {"done", "failed"}, headers=h, timeout=5.0)
        assert data["status"] == "done"

        rec = _wait_hitl_record(client, sid, "t1", h)
        assert rec["status"] == "timeout"
        assert rec["decided_by"] == ""
        assert rec["decided_at"]


def test_hitl_audit_survives_restart(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    cfg = _hitl_config(tmp_path)
    app1 = create_app(cfg)
    with TestClient(app1) as client:
        token = _register(client)["token"]
        h = _headers(token)
        sid = _start_hitl_session(client, app1, h, tmp_path)
        _wait_status(client, sid, {"waiting_hitl"}, headers=h)
        _wait_hitl_record(client, sid, "h1", h)
        r = client.post(
            f"/api/sessions/{sid}/hitl/h1",
            headers=h,
            json={"decision": "reject"},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "rejected"
        _wait_status(client, sid, {"done", "failed"}, headers=h, timeout=5.0)

    # Simulate a service restart against the same data_dir.
    app2 = create_app(cfg)
    with TestClient(app2) as client2:
        login = client2.post(
            "/api/auth/login",
            json={"username": "alice", "password": "pass1234"},
        )
        assert login.status_code == 200
        h2 = _headers(login.json()["token"])
        records = _hitl_records(client2, sid, h2)
        assert len(records) == 1
        rec = records[0]
        assert rec["action_id"] == "h1"
        assert rec["status"] == "rejected"
        assert rec["decided_by"] == "alice"
        assert rec["decided_at"]


def test_api_app_module_split():
    from safecode_harness.api import app as app_mod
    from safecode_harness.api.deps import _parse_bearer

    api_dir = Path(app_mod.__file__).resolve().parent
    app_lines = len(Path(app_mod.__file__).read_text(encoding="utf-8").splitlines())
    assert app_lines < 200
    for name in (
        "deps.py",
        "routes_auth.py",
        "routes_sessions.py",
        "routes_hitl.py",
        "routes_workspace.py",
    ):
        path = api_dir / name
        assert path.exists(), name
        assert len(path.read_text(encoding="utf-8").splitlines()) > 0
    assert _parse_bearer("Bearer abc") == "abc"
    assert _parse_bearer("Basic abc") is None


class SlowMockLLM:
    def __init__(self, delay_sec: float = 0.05) -> None:
        self._delay = delay_sec
        self._step = 0

    def complete(self, messages: list[Message], tools: list[ToolSpec]):
        time.sleep(self._delay)
        self._step += 1
        if self._step == 1:
            from safecode_harness.llm.port import ToolCall
            from safecode_harness.models import Action

            return ToolCall(Action(id="s1", tool="list_dir", args={"path": "."}))
        return FinalText("slow mock done")


def test_events_incremental_during_run(tmp_path):
    import asyncio

    from safecode_harness.governance.fence import WorkspaceFence
    from safecode_harness.governance.guardrail import Guardrail, GuardRules
    from safecode_harness.governance.hitl import HITLStateMachine
    from safecode_harness.loop import AgentLoop
    from safecode_harness.tools.router import ToolRouter

    async def run() -> None:
        loop = AgentLoop(
            workspace=tmp_path,
            llm=SlowMockLLM(delay_sec=0.08),
            tools=ToolRouter(tmp_path),
            fence=WorkspaceFence(tmp_path),
            guardrail=Guardrail(GuardRules(deny_patterns=[], ask_patterns=[])),
            hitl=HITLStateMachine(timeout_sec=1.0),
            max_steps=5,
        )
        task = asyncio.create_task(loop.run("incremental"))
        saw_step_start = False
        while not task.done():
            types = [e.type for e in loop.events]
            if "step_start" in types:
                saw_step_start = True
            if "done" in types:
                break
            await asyncio.sleep(0.02)
        await task
        assert saw_step_start
        assert any(e.type == "tool_result" for e in loop.events)

    asyncio.run(run())


def test_follow_up_resets_step_index(tmp_path):
    """Each question's step_start.step restarts from 1."""
    import asyncio

    from safecode_harness.governance.fence import WorkspaceFence
    from safecode_harness.governance.guardrail import Guardrail, GuardRules
    from safecode_harness.governance.hitl import HITLStateMachine
    from safecode_harness.llm.mock import MockLLM
    from safecode_harness.llm.port import FinalText, ToolCall
    from safecode_harness.loop import AgentLoop
    from safecode_harness.models import Action
    from safecode_harness.tools.router import ToolRouter

    async def run() -> None:
        llm = MockLLM(
            [
                ToolCall(Action("a1", "list_dir", {"path": "."})),
                FinalText("first done"),
                ToolCall(Action("a2", "list_dir", {"path": "."})),
                FinalText("second done"),
            ]
        )
        loop = AgentLoop(
            workspace=tmp_path,
            llm=llm,
            tools=ToolRouter(tmp_path),
            fence=WorkspaceFence(tmp_path),
            guardrail=Guardrail(GuardRules(deny_patterns=[], ask_patterns=[])),
            hitl=HITLStateMachine(timeout_sec=1.0),
            max_steps=0,
        )
        await loop.run("first question")
        await loop.continue_turn("second question")
        starts = [e for e in loop.events if e.type == "step_start"]
        by_turn: dict[int, list[int]] = {}
        for e in starts:
            turn = int(e.payload["turn"])
            by_turn.setdefault(turn, []).append(int(e.payload["step"]))
        assert by_turn[1][0] == 1
        assert by_turn[2][0] == 1
        assert max(by_turn[1]) >= 1
        assert max(by_turn[2]) >= 1

    asyncio.run(run())


def test_follow_up_resets_step_index_per_question(tmp_path):
    """Each user question restarts step numbering at 1 (not a global counter)."""
    import asyncio
    from pathlib import Path

    from safecode_harness.governance.fence import WorkspaceFence
    from safecode_harness.governance.guardrail import Guardrail, GuardRules
    from safecode_harness.governance.hitl import HITLStateMachine
    from safecode_harness.llm.mock import MockLLM
    from safecode_harness.llm.port import FinalText, ToolCall
    from safecode_harness.loop import AgentLoop
    from safecode_harness.models import Action
    from safecode_harness.tools.router import ToolRouter

    async def run() -> None:
        llm = MockLLM(
            [
                ToolCall(Action("a1", "list_dir", {"path": "."})),
                FinalText("first done"),
                ToolCall(Action("a2", "list_dir", {"path": "."})),
                FinalText("second done"),
            ]
        )
        loop = AgentLoop(
            workspace=Path(tmp_path),
            llm=llm,
            tools=ToolRouter(tmp_path),
            fence=WorkspaceFence(tmp_path),
            guardrail=Guardrail(GuardRules(deny_patterns=[], ask_patterns=[])),
            hitl=HITLStateMachine(timeout_sec=1.0),
            max_steps=0,
        )
        await loop.run("question one")
        await loop.continue_turn("question two")

        starts = [e for e in loop.events if e.type == "step_start"]
        assert starts
        turn1 = [e for e in starts if e.payload.get("turn") == 1]
        turn2 = [e for e in starts if e.payload.get("turn") == 2]
        assert turn1 and turn2
        assert turn1[0].payload["step"] == 1
        assert turn2[0].payload["step"] == 1
        assert max(e.payload["step"] for e in turn1) >= 1
        assert turn2[0].payload["step"] == 1

        users = [e for e in loop.events if e.type == "user_message"]
        assert [u.payload["turn"] for u in users] == [1, 2]

    asyncio.run(run())


def test_events_stream_endpoint(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    h = _headers(token)
    created = client.post(
        "/api/sessions",
        headers=h,
        json={"task": "stream", "workspace": str(tmp_path), "use_real_llm": False},
    ).json()
    sid = created["id"]

    with client.stream(
        "GET",
        f"/api/sessions/{sid}/events/stream?since=0",
        headers=h,
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")
        body = resp.iter_text().__next__()
        assert "event: event" in body
        assert "step_start" in body or "done" in body


def test_events_stream_accepts_query_token(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(_demo_config(tmp_path)))
    token = _register(client)["token"]
    created = client.post(
        "/api/sessions",
        headers=_headers(token),
        json={"task": "sse token", "workspace": str(tmp_path), "use_real_llm": False},
    ).json()
    sid = created["id"]
    with client.stream(
        "GET",
        f"/api/sessions/{sid}/events/stream?since=0&token={token}",
    ) as resp:
        assert resp.status_code == 200
        body = resp.iter_text().__next__()
        assert "event: event" in body
