import keyring
from fastapi.testclient import TestClient
from keyring.backend import KeyringBackend

from safecode_harness.api.app import create_app
from safecode_harness.config import AppConfig


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self._d: dict[tuple[str, str], str] = {}

    def set_password(self, s: str, u: str, p: str) -> None:
        self._d[(s, u)] = p

    def get_password(self, s: str, u: str) -> str | None:
        return self._d.get((s, u))

    def delete_password(self, s: str, u: str) -> None:
        self._d.pop((s, u), None)


def test_index_served(tmp_path):
    keyring.set_keyring(MemoryKeyring())
    client = TestClient(create_app(AppConfig(mode="demo", workspace=str(tmp_path))))
    r = client.get("/")
    assert r.status_code == 200
    assert "SafeCode" in r.text
