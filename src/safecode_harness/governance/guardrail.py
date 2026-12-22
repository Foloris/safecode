from __future__ import annotations

import re
from dataclasses import dataclass, field

from safecode_harness.models import Action, Verdict, VerdictKind

DEFAULT_SENSITIVE_WRITE_PATTERNS: list[str] = [
    r"(?:^|[/\\])\.env(?:\.[^/\\]+)?$",
    r"(?:^|[/\\])\.git(?:[/\\]|$)",
    r"(?:^|[/\\])Dockerfile(?:\.[^/\\]+)?$",
    r"(?:^|[/\\])\.gitlab-ci\.yml$",
    r"(?:^|[/\\])id_(?:rsa|ed25519|ecdsa|dsa)$",
    r"\.(?:pem|key)$",
]

DEFAULT_SENSITIVE_READ_PATTERNS: list[str] = [
    r"(?:^|[/\\])\.env(?:\.[^/\\]+)?$",
    r"(?:^|[/\\])id_(?:rsa|ed25519|ecdsa|dsa)$",
    r"\.(?:pem|key)$",
]


def _extract_substitutions(text: str) -> list[str]:
    """Extract command substitutions from $(...) and backticks."""
    found: list[str] = []
    i = 0
    n = len(text)
    in_single = False
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and not in_single:
            i += 2
            continue
        if ch == "'":
            in_single = not in_single
            i += 1
            continue
        if not in_single and ch == "$" and i + 1 < n and text[i + 1] == "(":
            depth = 1
            start = i + 2
            j = start
            while j < n and depth > 0:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if text[j] == "(":
                    depth += 1
                elif text[j] == ")":
                    depth -= 1
                j += 1
            if depth == 0:
                inner = text[start : j - 1].strip()
                if inner:
                    found.append(inner)
                i = j
                continue
        if not in_single and ch == "`":
            start = i + 1
            j = start
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if text[j] == "`":
                    inner = text[start:j].strip()
                    if inner:
                        found.append(inner)
                    break
                j += 1
            i = j + 1
            continue
        i += 1
    return found


def split_shell_segments(command: str) -> list[str]:
    """Split a shell command into segments while respecting quotes and nested substitutions."""
    segments: list[str] = []

    def _split_one(cmd: str, depth: int = 0) -> None:
        if depth > 4:
            return
        buf: list[str] = []
        i = 0
        n = len(cmd)
        quote: str | None = None

        def _flush() -> None:
            seg = "".join(buf).strip()
            buf.clear()
            if seg:
                segments.append(seg)

        while i < n:
            ch = cmd[i]
            if ch == "\\" and i + 1 < n and quote != "'":
                buf.append(ch)
                buf.append(cmd[i + 1])
                i += 2
                continue
            if quote:
                buf.append(ch)
                if ch == quote:
                    quote = None
                i += 1
                continue
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
                i += 1
                continue
            if ch in (";", "\n", "\r"):
                _flush()
                i += 1
                continue
            if ch == "&" and i + 1 < n and cmd[i + 1] == "&":
                _flush()
                i += 2
                continue
            if ch == "|":
                _flush()
                if i + 1 < n and cmd[i + 1] == "|":
                    i += 2
                else:
                    i += 1
                continue
            buf.append(ch)
            i += 1
        _flush()

        for nested in _extract_substitutions(cmd):
            _split_one(nested, depth + 1)

    _split_one(command, 0)
    return segments


@dataclass
class GuardRules:
    deny_patterns: list[str]
    ask_patterns: list[str]
    sensitive_write_patterns: list[str] = field(
        default_factory=lambda: list(DEFAULT_SENSITIVE_WRITE_PATTERNS)
    )
    sensitive_read_patterns: list[str] = field(
        default_factory=lambda: list(DEFAULT_SENSITIVE_READ_PATTERNS)
    )


class Guardrail:
    def __init__(self, rules: GuardRules) -> None:
        self._deny = [re.compile(p, re.I) for p in rules.deny_patterns]
        self._ask = [re.compile(p, re.I) for p in rules.ask_patterns]
        self._sensitive_write = [
            re.compile(p, re.I) for p in rules.sensitive_write_patterns
        ]
        self._sensitive_read = [
            re.compile(p, re.I) for p in rules.sensitive_read_patterns
        ]

    def _matches_any(self, patterns: list[re.Pattern[str]], text: str) -> int | None:
        for i, pat in enumerate(patterns):
            if pat.search(text):
                return i
        return None

    def classify(self, action: Action) -> Verdict:
        if action.tool == "read_file":
            raw_path = str(action.args.get("path", "")).strip()
            hit = self._matches_any(self._sensitive_read, raw_path)
            if hit is not None:
                return Verdict(
                    VerdictKind.DENY,
                    f"blocked reading sensitive file: {raw_path}",
                    "sensitive_read",
                )
            return Verdict(VerdictKind.ALLOW, "read-only tool", "default_allow")

        if action.tool == "list_dir":
            return Verdict(VerdictKind.ALLOW, "read-only tool", "default_allow")

        if action.tool in {"write_file", "apply_patch"}:
            raw_path = str(action.args.get("path", "")).strip()
            hit = self._matches_any(self._sensitive_write, raw_path)
            if hit is not None:
                return Verdict(
                    VerdictKind.ASK,
                    f"modifying sensitive file requires approval: {raw_path}",
                    "sensitive_write",
                )
            return Verdict(VerdictKind.ALLOW, "workspace write", "write_allow")

        if action.tool in {"run_shell", "run_tests"}:
            cmd = str(action.args.get("command") or action.args.get("args") or "")
            if not cmd:
                return Verdict(VerdictKind.ALLOW, "default allow", "default_allow")

            # Check full command first (catches cross-pipe rules like `curl ... | sh`),
            # then inspect every decomposed segment (catches `&&`, `;`, `$(...)`, backticks).
            candidates = [cmd] + split_shell_segments(cmd)
            for candidate in candidates:
                hit = self._matches_any(self._deny, candidate)
                if hit is not None:
                    return Verdict(
                        VerdictKind.DENY,
                        f"matched deny rule {hit} in segment: {candidate[:80]}",
                        f"deny_{hit}",
                    )
            for candidate in candidates:
                hit = self._matches_any(self._ask, candidate)
                if hit is not None:
                    return Verdict(
                        VerdictKind.ASK,
                        f"matched ask rule {hit} in segment: {candidate[:80]}",
                        f"ask_{hit}",
                    )

        return Verdict(VerdictKind.ALLOW, "default allow", "default_allow")
