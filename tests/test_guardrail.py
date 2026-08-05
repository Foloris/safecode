from safecode_harness.models import Action, VerdictKind
from safecode_harness.governance.guardrail import Guardrail, GuardRules


def rules() -> GuardRules:
    return GuardRules(
        deny_patterns=[r"rm\s+-rf\s+/(?:\s|$)", r"curl\s+.+\|\s*sh"],
        ask_patterns=[r"rm\s+-rf", r"git\s+push\s+--force", r"git\s+reset\s+--hard"],
    )


def test_deny_rm_root():
    g = Guardrail(rules())
    a = Action(id="1", tool="run_shell", args={"command": "rm -rf /"})
    assert g.classify(a).kind == VerdictKind.DENY


def test_ask_rm_rf_project():
    g = Guardrail(rules())
    a = Action(id="2", tool="run_shell", args={"command": "rm -rf build"})
    assert g.classify(a).kind == VerdictKind.ASK


def test_allow_read():
    g = Guardrail(rules())
    a = Action(id="3", tool="read_file", args={"path": "a.py"})
    assert g.classify(a).kind == VerdictKind.ALLOW
