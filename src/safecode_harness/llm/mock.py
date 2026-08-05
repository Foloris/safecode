from __future__ import annotations

from safecode_harness.llm.port import LLMResult, Message, ToolSpec


class MockLLM:
    def __init__(self, script: list[LLMResult]) -> None:
        self._script = list(script)
        self._i = 0

    def complete(self, messages: list[Message], tools: list[ToolSpec]) -> LLMResult:
        if self._i >= len(self._script):
            from safecode_harness.llm.port import FinalText

            return FinalText("mock script exhausted")
        item = self._script[self._i]
        self._i += 1
        return item
