from __future__ import annotations

import os
from pathlib import Path

SERVICE = "safecode-harness"
USERNAME = "api_key"
ENV_KEY = "SAFECODE_API_KEY"


def _use_os_keyring() -> bool:
    """OS keyring is unreliable in Docker/Render; opt-in via env."""
    flag = (os.environ.get("SAFECODE_USE_KEYRING") or "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    if flag in {"0", "false", "no"}:
        return False
    # Auto-disable inside containers.
    if Path("/.dockerenv").exists():
        return False
    if (os.environ.get("RENDER") or "").strip():
        return False
    return True


class KeyringCredentials:
    """Prefer OS keyring on desktops; env/file fallback for cloud."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        self._file: Path | None = None
        if data_dir:
            root = Path(data_dir).expanduser().resolve()
            root.mkdir(parents=True, exist_ok=True)
            self._file = root / "api_key"

    def set_key(self, secret: str) -> None:
        secret = (secret or "").strip()
        if not secret:
            raise ValueError("api key must not be empty")
        stored = False
        if _use_os_keyring():
            try:
                import keyring

                keyring.set_password(SERVICE, USERNAME, secret)
                stored = True
            except Exception:
                pass
        os.environ[ENV_KEY] = secret
        if self._file is not None:
            self._file.write_text(secret, encoding="utf-8")
            stored = True
        if not stored:
            # Last resort: process env only (lost on restart).
            stored = True
        if not stored:
            raise RuntimeError("unable to persist API key")

    def get_key(self) -> str | None:
        if _use_os_keyring():
            try:
                import keyring

                value = keyring.get_password(SERVICE, USERNAME)
                if value:
                    return value
            except Exception:
                pass
        env = (os.environ.get(ENV_KEY) or "").strip()
        if env:
            return env
        if self._file is not None and self._file.exists():
            try:
                text = self._file.read_text(encoding="utf-8").strip()
                return text or None
            except OSError:
                return None
        return None

    def status(self) -> dict[str, bool]:
        try:
            return {"configured": self.get_key() is not None}
        except Exception:
            return {"configured": False}

    def clear(self) -> None:
        if _use_os_keyring():
            try:
                import keyring

                keyring.delete_password(SERVICE, USERNAME)
            except Exception:
                pass
        os.environ.pop(ENV_KEY, None)
        if self._file is not None and self._file.exists():
            try:
                self._file.unlink()
            except OSError:
                pass
