from pathlib import Path

from safecode_harness.config import load_config


def test_load_demo_config_with_deny(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("MODE", raising=False)
    cfg_path = tmp_path / "safecode.yaml"
    cfg_path.write_text(
        """
mode: demo
workspace: /tmp/ws
guardrails:
  deny_patterns:
    - 'rm\\s+-rf\\s+/'
hitl:
  timeout_sec: 12
test_command: pytest -q
""".strip(),
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.mode == "demo"
    assert cfg.workspace == "/tmp/ws"
    assert cfg.hitl.timeout_sec == 12.0
    assert any("rm" in p for p in cfg.guardrails.deny_patterns)


def test_mode_env_overrides_yaml(tmp_path: Path, monkeypatch):
    cfg_path = tmp_path / "safecode.yaml"
    cfg_path.write_text("mode: demo\n", encoding="utf-8")
    monkeypatch.setenv("MODE", "local")
    cfg = load_config(cfg_path)
    assert cfg.mode == "local"
