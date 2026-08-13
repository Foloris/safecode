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


def test_file_store_roundtrip(tmp_path, monkeypatch):
    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    monkeypatch.delenv("SAFECODE_USE_KEYRING", raising=False)
    from importlib import reload
    import safecode_harness.credentials.keyring_store as mod

    reload(mod)
    c = mod.KeyringCredentials(tmp_path)
    assert c.status() == {"configured": False}
    c.set_key("secret-value")
    assert c.status() == {"configured": True}
    assert c.get_key() == "secret-value"
    assert "secret-value" not in str(c.status())
    c.clear()
    assert c.get_key() is None
    assert c.status() == {"configured": False}


def test_env_overrides_file(tmp_path, monkeypatch):
    monkeypatch.setenv("SAFECODE_API_KEY", "from-env")
    from importlib import reload
    import safecode_harness.credentials.keyring_store as mod

    reload(mod)
    c = mod.KeyringCredentials(tmp_path)
    assert c.get_key() == "from-env"
    assert c.status() == {"configured": True}


def test_optional_keyring(tmp_path, monkeypatch):
    monkeypatch.setenv("SAFECODE_USE_KEYRING", "1")
    monkeypatch.delenv("SAFECODE_API_KEY", raising=False)
    keyring.set_keyring(MemoryKeyring())
    from importlib import reload
    import safecode_harness.credentials.keyring_store as mod

    reload(mod)
    c = mod.KeyringCredentials(tmp_path)
    c.set_key("via-keyring")
    assert c.get_key() == "via-keyring"
