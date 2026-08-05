from __future__ import annotations

import re
from dataclasses import dataclass

from safecode_harness.models import Action, Verdict, VerdictKind


@dataclass
class GuardRules:
    deny_patterns: list[str]
    ask_patterns: list[str]


class Guardrail:
    def __init__(self, rules: GuardRules) -> None:
        self._deny = [re.compile(p, re.I) for p in rules.deny_patterns]
        self._ask = [re.compile(p, re.I) for p in rules.ask_patterns]

    def classify(self, action: Action) -> Verdict:
        if action.tool in {"read_file", "list_dir"}:
            return Verdict(VerdictKind.ALLOW, "read-only tool", "default_allow")
        cmd = ""
        if action.tool in {"run_shell", "run_tests"}:
            cmd = str(action.args.get("command") or action.args.get("args") or "")
        for i, pat in enumerate(self._deny):
            if cmd and pat.search(cmd):
                return Verdict(VerdictKind.DENY, f"matched deny rule {i}", f"deny_{i}")
        for i, pat in enumerate(self._ask):
            if cmd and pat.search(cmd):
                return Verdict(VerdictKind.ASK, f"matched ask rule {i}", f"ask_{i}")
        if action.tool == "write_file":
            return Verdict(VerdictKind.ALLOW, "workspace write", "write_allow")
        return Verdict(VerdictKind.ALLOW, "default allow", "default_allow")
