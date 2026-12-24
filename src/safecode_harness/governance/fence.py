from __future__ import annotations

from pathlib import Path

from safecode_harness.models import Action, Verdict, VerdictKind
from safecode_harness.tools.paths import resolve_in_workspace

_PATH_KEYS = ("path", "cwd")


class WorkspaceFence:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _candidate(self, raw: str) -> Path:
        return resolve_in_workspace(self.root, raw)

    def check(self, action: Action) -> Verdict | None:
        for key in _PATH_KEYS:
            if key not in action.args:
                continue
            raw = action.args[key]
            try:
                cand = self._candidate(str(raw))
                # Inspect intermediate symlink components before resolving to block nested link escapes.
                cur = cand
                while True:
                    if cur.is_symlink():
                        try:
                            target = cur.resolve()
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
                    if cur == self.root or cur.parent == cur:
                        break
                    cur = cur.parent
                resolved = cand.resolve()
            except (OSError, ValueError):
                return Verdict(VerdictKind.DENY, f"path escapes workspace: {raw}", "fence")
            if not resolved.is_relative_to(self.root):
                return Verdict(
                    VerdictKind.DENY, f"path escapes workspace: {raw}", "fence"
                )
        return None
