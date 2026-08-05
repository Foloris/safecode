import asyncio

from safecode_harness.governance.hitl import HITLStateMachine
from safecode_harness.models import HITLStatus


def test_approve_path():
    async def run():
        h = HITLStateMachine(timeout_sec=1)
        task = asyncio.create_task(h.request("a1"))
        await asyncio.sleep(0)
        h.resolve("a1", HITLStatus.APPROVED)
        d = await task
        assert d.status == HITLStatus.APPROVED

    asyncio.run(run())


def test_timeout_path():
    async def run():
        h = HITLStateMachine(timeout_sec=0.05)
        d = await h.request("a2")
        assert d.status == HITLStatus.TIMEOUT

    asyncio.run(run())


def test_reject_path():
    async def run():
        h = HITLStateMachine(timeout_sec=1)
        task = asyncio.create_task(h.request("a3"))
        await asyncio.sleep(0)
        h.resolve("a3", HITLStatus.REJECTED)
        d = await task
        assert d.status == HITLStatus.REJECTED

    asyncio.run(run())
