from __future__ import annotations

import keyring

SERVICE = "safecode-harness"
USERNAME = "api_key"


class KeyringCredentials:
    def set_key(self, secret: str) -> None:
        keyring.set_password(SERVICE, USERNAME, secret)

    def get_key(self) -> str | None:
        return keyring.get_password(SERVICE, USERNAME)

    def status(self) -> dict[str, bool]:
        return {"configured": self.get_key() is not None}

    def clear(self) -> None:
        try:
            keyring.delete_password(SERVICE, USERNAME)
        except keyring.errors.PasswordDeleteError:
            pass
