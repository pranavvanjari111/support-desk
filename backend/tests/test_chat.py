import asyncio

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from mongomock_motor import AsyncMongoMockClient

from app.db.seed import seed
from app.graph.workflow import Route
from app.services import runs


class Fake(GenericFakeChatModel):
    def with_structured_output(self, schema, **kwargs):
        return RunnableLambda(lambda _: Route(intent="greeting", next_agent="finish"))


def test_run_streams_and_stores_reply():
    async def go():
        db = AsyncMongoMockClient()["t"]
        await seed(db)
        conv = {"_id": "c1", "customer_id": "CUS-1"}
        await db.conversations.insert_one(dict(conv))
        eid = await runs.start(db, lambda: Fake(messages=iter([AIMessage(content="hello there friend")])),
                               conv, "hi")
        await asyncio.gather(*runs.tasks)
        events = runs.streams[eid]
        tokens = [e["text"] for e in events if e["type"] == "token"]
        assert len(tokens) > 1 and "".join(tokens) == "hello there friend"
        assert events[-1]["status"] == "completed"
        assert await db.messages.count_documents({"conversation_id": "c1"}) == 2
        assert not runs.busy
    asyncio.run(go())


class ToolFake(GenericFakeChatModel):
    plan: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema, **kwargs):
        return RunnableLambda(lambda _: self.plan.pop(0))


def test_events_follow_real_execution_and_are_redacted():
    async def go():
        db = AsyncMongoMockClient()["t"]
        await seed(db)
        conv = {"_id": "c2", "customer_id": "CUS-1"}
        await db.conversations.insert_one(dict(conv))
        model = ToolFake(disable_streaming=True, plan=[Route(intent="track", next_agent="order"),
                               Route(intent="track", next_agent="finish")],
                         messages=iter([
                             AIMessage(content="", tool_calls=[{"name": "get_order_details",
                                       "args": {"order_id": "ORD-1001"}, "id": "1"}]),
                             AIMessage(content="found"), AIMessage(content="shipped")]))
        eid = await runs.start(db, lambda: model, conv, "where?")
        await asyncio.gather(*runs.tasks)
        events = await db.execution_events.find({"execution_id": eid}).to_list(100)
        kinds = [e["event_type"] for e in events]
        for kind in ("agent_selected", "agent_started", "tool_called", "tool_completed",
                     "agent_completed", "supervisor_resumed", "execution_completed"):
            assert kind in kinds, kinds
        done = next(e for e in events if e["event_type"] == "tool_completed")
        assert done["output"]["tracking_number"] == "***" and done["status"] == "completed"
    asyncio.run(go())
