from pathlib import Path

from safecode_harness.models import MemoryRecord
from safecode_harness.memory.file_memory import FileMemory


def test_recent_returns_latest(tmp_path: Path):
    mem = FileMemory(tmp_path)
    mem.add(MemoryRecord(id="1", kind="summary", text="first", tags=["a"]))
    mem.add(MemoryRecord(id="2", kind="summary", text="second", tags=["b"]))
    recent = mem.recent(1)
    assert len(recent) == 1
    assert recent[0].id == "2"
    assert recent[0].text == "second"


def test_search_by_tag(tmp_path: Path):
    mem = FileMemory(tmp_path)
    mem.add(MemoryRecord(id="1", kind="convention", text="use pytest", tags=["test", "style"]))
    mem.add(MemoryRecord(id="2", kind="decision", text="deny rm", tags=["security"]))
    found = mem.search("security")
    assert len(found) == 1
    assert found[0].id == "2"
