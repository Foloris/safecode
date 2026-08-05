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
