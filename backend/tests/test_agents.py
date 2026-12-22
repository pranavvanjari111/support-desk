import asyncio

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from mongomock_motor import AsyncMongoMockClient

from app.db.seed import seed
from app.rag.store import KnowledgeBase
from tests.fakes import Words
from app.graph.workflow import Route, build_graph
from app.tools.support import build_tools


class Fake(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


async def fresh_db():
    db = AsyncMongoMockClient()["t"]
    await seed(db)
    return db


@pytest.mark.parametrize("agent,tool,args", [
    ("knowledge", "search_knowledge_base", {"query": "refund"}),
    ("order", "get_order_details", {"order_id": "ORD-1001"}),
    ("payment", "get_payment_details", {"order_id": "ORD-1002"}),
    ("escalation", "create_support_ticket",
     {"issue": "help", "priority": "low", "escalation_reason": "asked"}),
])
def test_each_agent_runs_its_tool(agent, tool, args):
    async def run():
        db = await fresh_db()
        kb = KnowledgeBase(db, Words())
        await kb.ingest("policy_refund.md", b"refund policy")
        model = Fake(messages=iter([
            AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": "1"}]),
            AIMessage(content="done"), AIMessage(content="ok")]))
        routes = iter([Route(intent="x", next_agent=agent),
                       Route(intent="x", next_agent="finish")])
        graph = build_graph(db, model, RunnableLambda(lambda _: next(routes)), kb)
        out = await graph.ainvoke({"customer_id": "CUS-1", "conversation_id": "c",
                                   "user_message": "m"})
        assert out["tool_results"][0]["tool"] == tool
        assert "error" not in out["tool_results"][0]["output"].lower()
        assert out["final_response"] == "ok"
    asyncio.run(run())


def test_business_rules():
    async def run():
        db = await fresh_db()
        tools = {t.name: t for group in build_tools(db, "CUS-1", "c").values() for t in group}

        async def call(name, **args):
            return await tools[name].ainvoke(args)

        assert "error" in await call("get_order_details", order_id="ORD-1004")
        assert "error" in await call("cancel_order", order_id="ORD-1001")
        assert (await call("cancel_order", order_id="ORD-1002"))["order_status"] == "cancelled"
        assert "error" in await call("cancel_order", order_id="ORD-1002")
        assert "error" in await call("create_refund_request", payment_id="PAY-1001-1", reason="r")
        # Cancelled and charged twice: both charges are refundable, once each.
        for i in (1, 2):
            r = await call("create_refund_request", payment_id=f"PAY-1002-{i}", reason="r")
            assert r["status"] == "approval_required"
        assert "error" in await call("create_refund_request", payment_id="PAY-1002-1", reason="r")
    asyncio.run(run())
