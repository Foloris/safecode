from __future__ import annotations

import os
from pathlib import Path

SERVICE = "safecode-harness"
USERNAME = "api_key"
ENV_KEY = "SAFECODE_API_KEY"


def _use_os_keyring() -> bool:
    """OS keyring is opt-in only.

    Docker/Render/Linux containers frequently crash or hang when keyring
    talks to a missing secrets service; never enable it unless explicitly asked.
    """
    flag = (os.environ.get("SAFECODE_USE_KEYRING") or "").strip().lower()
    return flag in {"1", "true", "yes"}


class KeyringCredentials:
    """File + env credentials; optional OS keyring when SAFECODE_USE_KEYRING=1."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        root = Path(data_dir or (Path.home() / ".safecode")).expanduser().resolve()
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError:
            root = Path("/tmp/safecode-data")
            root.mkdir(parents=True, exist_ok=True)
        self._file = root / "api_key"

    def set_key(self, secret: str) -> None:
        secret = (secret or "").strip()
        if not secret:
            raise ValueError("api key must not be empty")
        if _use_os_keyring():
            try:
                import keyring

                keyring.set_password(SERVICE, USERNAME, secret)
            except Exception:
                pass
        os.environ[ENV_KEY] = secret
        self._file.write_text(secret, encoding="utf-8")

    def get_key(self) -> str | None:
        env = (os.environ.get(ENV_KEY) or "").strip()
        if env:
            return env
        try:
            if self._file.exists():
                text = self._file.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except OSError:
            pass
        if _use_os_keyring():
            try:
                import keyring

                value = keyring.get_password(SERVICE, USERNAME)
                if value:
                    return value
            except Exception:
                pass
        return None

    def status(self) -> dict[str, bool]:
        try:
            return {"configured": self.get_key() is not None}
        except Exception:
            return {"configured": False}

    def clear(self) -> None:
        os.environ.pop(ENV_KEY, None)
        try:
            if self._file.exists():
                self._file.unlink()
        except OSError:
            pass
        if _use_os_keyring():
            try:
                import keyring

                keyring.delete_password(SERVICE, USERNAME)
            except Exception:
                pass
