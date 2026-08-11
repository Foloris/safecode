import keyring
from keyring.backend import KeyringBackend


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


def test_status_hides_secret():
    keyring.set_keyring(MemoryKeyring())
    from safecode_harness.credentials.keyring_store import KeyringCredentials

    c = KeyringCredentials()
    c.set_key("secret-value")
    assert c.status() == {"configured": True}
    assert "secret-value" not in str(c.status())
    c.clear()
    assert c.status() == {"configured": False}


def test_get_key_roundtrip():
    keyring.set_keyring(MemoryKeyring())
    from safecode_harness.credentials.keyring_store import KeyringCredentials

    c = KeyringCredentials()
    assert c.get_key() is None
    c.set_key("abc")
    assert c.get_key() == "abc"


def test_env_and_file_fallback(tmp_path, monkeypatch):
    keyring.set_keyring(MemoryKeyring())
    from safecode_harness.credentials.keyring_store import KeyringCredentials

    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    c = KeyringCredentials(tmp_path)
    assert c.status() == {"configured": False}

    monkeypatch.setenv("SAFECODE_API_KEY", "from-env")
    assert c.get_key() == "from-env"
    assert c.status() == {"configured": True}

    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    c.set_key("from-file")
    assert (tmp_path / "api_key").read_text(encoding="utf-8") == "from-file"
    assert c.get_key() == "from-file"
    c.clear()
    assert c.get_key() is None
