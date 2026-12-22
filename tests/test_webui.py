import keyring
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from safecode_harness.api.app import create_app
from safecode_harness.config import AppConfig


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


def test_index_served(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(
        create_app(AppConfig(mode="demo", workspace=str(tmp_path), data_dir=str(tmp_path / "data")))
    )
    r = client.get("/")
    assert r.status_code == 200
    assert "SafeCode" in r.text
    assert 'id="hitl-overlay"' in r.text
    assert 'id="auth-gate"' not in r.text
    assert 'id="auth-form"' not in r.text
    assert 'id="logout-btn"' not in r.text
    assert "演示模式" in r.text
    assert "Accept" in r.text
    assert "Deny" in r.text
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "findPendingHitl" in js.text
    assert "apiFetch" in js.text
    assert "loadServerConfig" in js.text
    assert "workspace-apply" in js.text
    assert "workspace-root-chip" in js.text
    assert "bootstrapAuth" not in js.text
    assert "session-delete" in js.text
    assert "/api/auth/login" not in js.text
    assert "codeBlock" in js.text
    assert "renderArgs" in js.text
    assert "applyEvents" in js.text
    assert "copy-btn" in js.text
    assert "formatDoneContent" in js.text
    assert "renderProseMarkdown" in js.text
    assert "renderInlineMarkdown" in js.text
    assert "normalizeProse" in js.text
    assert "renderMarkdownTable" in js.text
    assert "isTableSeparator" in js.text
    assert "md-table" in client.get("/static/styles.css").text
    assert "md-fence" in client.get("/static/styles.css").text
    assert "groupEventsForDisplay" in js.text
    assert "buildGroupedStepCard" in js.text
    assert "refreshSessionList" in js.text
    assert "startEventStream" in js.text
    assert "drainRevealQueue" in js.text
    assert "追问" in js.text
    assert "/messages" in js.text
    assert "sessionTitleOf" in js.text
    assert "renderQuestionToc" in js.text
    assert "jumpToQuestion" in js.text
    assert "annotateTurnSteps" in js.text
    assert "Q${turn}·#${local}" in js.text or "Q${turn}" in js.text
    assert 'id="followup-hint"' not in r.text
    assert 'id="toc-drawer"' in r.text
    assert 'id="dock"' in r.text
    assert 'id="pause-btn"' in r.text
    assert 'id="regen-btn"' not in r.text
    assert 'id="regen-overlay"' in r.text
    assert "regen-turn-btn" in js.text
    assert "pauseSession" in js.text
    assert "regenerateSession" in js.text
    assert "trimTraceToKeptEvents" in js.text
    assert "/cancel" in js.text
    assert "/regenerate" in js.text
    assert "turn-regen" in client.get("/static/styles.css").text
    assert 'id="dock-files-btn"' in r.text
    assert 'id="dock-term-btn"' in r.text
    assert 'id="tools-sheet"' in r.text
    assert "API 配置" in r.text
    assert "模型设置" in r.text
    assert "凭据与模型设置" not in r.text
    assert "setToolsSheet" in js.text
    assert "runBtn.textContent = \"发送\"" in js.text or 'runBtn.textContent = "发送"' in js.text
    assert 'followup ? "追问"' not in js.text
    assert "replayTraceStaggered" in js.text
    assert "refreshWorkspace" in js.text
    assert "runTerminalCommand" in js.text
    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert "code-fold" in css.text
    assert "session-item" in css.text
    assert "session-delete" in css.text
    assert "auth-gate" in css.text
    assert "toc-drawer" in css.text
    assert "toc-rail" in css.text
    assert "tools-sheet" in css.text
    assert "ws-browse" in css.text
    assert "ws-preview-panel" in css.text
    assert "term-out" in css.text
    assert "dock-box" in css.text
    assert "dock-tool-btn" in css.text
    assert "dock-pause" in css.text
    assert "settings-stack" in css.text
    assert "showWorkspaceBrowse" in js.text
    assert "showWorkspacePreview" in js.text
