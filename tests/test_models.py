from safecode_harness.models import Action, Verdict, VerdictKind


def test_verdict_deny_has_reason():
    v = Verdict(kind=VerdictKind.DENY, reason="outside workspace", rule_id="fence")
    assert v.kind == VerdictKind.DENY
    assert "workspace" in v.reason


def test_action_fields():
    a = Action(id="1", tool="read_file", args={"path": "a.py"})
    assert a.tool == "read_file"
