from __future__ import annotations

from pathlib import Path

from safecode_harness.tools.fs import resolve_in_workspace
from safecode_harness.models import Action, Verdict, VerdictKind

_PATH_KEYS = ("path", "cwd")


class WorkspaceFence:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _candidate(self, raw: str) -> Path:
        return resolve_in_workspace(self.root, str(raw))

    def check(self, action: Action) -> Verdict | None:
        for key in _PATH_KEYS:
            if key not in action.args:
                continue
            raw = action.args[key]
            try:
                cand = self._candidate(str(raw))
                # Check the link itself before following (avoid resolve-then-is_symlink).
                if cand.is_symlink():
                    try:
                        target = cand.resolve()
                    except OSError:
                        return Verdict(
                            VerdictKind.DENY, f"unresolvable symlink: {raw}", "fence"
                        )
                    if not target.is_relative_to(self.root):
                        return Verdict(
                            VerdictKind.DENY,
                            f"symlink escapes workspace: {raw}",
                            "fence",
                        )
                resolved = cand.resolve()
            except OSError:
                return Verdict(VerdictKind.DENY, f"unresolvable path: {raw}", "fence")
            if not resolved.is_relative_to(self.root):
                return Verdict(
                    VerdictKind.DENY, f"path escapes workspace: {raw}", "fence"
                )
        return None
