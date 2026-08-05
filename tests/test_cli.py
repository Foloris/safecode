import keyring
from keyring.backend import KeyringBackend

from safecode_harness.cli import main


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


def test_cred_status_not_configured(capsys):
    keyring.set_keyring(MemoryKeyring())
    code = main(["cred", "status"])
    assert code == 0
    out = capsys.readouterr().out.strip()
    assert out == "not configured"
