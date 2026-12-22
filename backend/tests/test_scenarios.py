import asyncio

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from mongomock_motor import AsyncMongoMockClient

from app.db.seed import seed
from app.graph.workflow import Route, build_graph
from app.tools.support import build_tools
from tests.test_chat import ToolFake


def test_two_agents_collaborate():
    async def run():
        db = AsyncMongoMockClient()["t"]
        await seed(db)
        model = ToolFake(disable_streaming=True,
                         plan=[Route(intent="x", next_agent=a) for a in ("order", "knowledge", "finish")],
                         messages=iter([AIMessage(content=c) for c in ("order", "policy", "both")]))
        out = await build_graph(db, model, checkpointer=InMemorySaver()).ainvoke(
            {"customer_id": "CUS-2", "conversation_id": "c", "user_message": "m"},
            {"configurable": {"thread_id": "s"}})
        assert [r["agent"] for r in out["agent_results"]] == ["order", "knowledge"]
    asyncio.run(run())


def test_new_tools():
    async def run():
        db = AsyncMongoMockClient()["t"]
        await seed(db)
        tools = {t.name: t for g in build_tools(db, "CUS-1", "c").values() for t in g}
        assert (await tools["check_payment_status"].ainvoke({"order_id": "ORD-1002"}))["duplicate"]
        assert (await tools["check_refund_eligibility"].ainvoke({"payment_id": "PAY-1002-2"}))["eligible"]
        assert not (await tools["check_refund_eligibility"].ainvoke({"payment_id": "PAY-1001-1"}))["eligible"]
        assert "error" in await tools["check_order_status"].ainvoke({"order_id": "ORD-1007"})
        assert "error" in await tools["escalate_to_human"].ainvoke({"ticket_id": "TKT-1"})
    asyncio.run(run())
