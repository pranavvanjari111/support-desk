import asyncio

import mongomock
import pytest
from mongomock.collection import BulkOperationBuilder
from langchain_core.messages import AIMessage
from langgraph.checkpoint.mongodb import MongoDBSaver
from mongomock_motor import AsyncMongoMockClient

from app.db.seed import seed
from app.graph.workflow import Route
from app.services import runs
from tests.test_chat import ToolFake


@pytest.mark.parametrize("approved,expected", [(True, "cancelled"), (False, "processing")])
@pytest.mark.parametrize("saver", ["memory", "mongo"])
def test_pause_then_resume(approved, expected, saver, monkeypatch):
    if saver == "mongo":
        original = BulkOperationBuilder.add_update  # mongomock doesn't accept pymongo's `sort`
        monkeypatch.setattr(BulkOperationBuilder, "add_update",
                            lambda self, *a, sort=None, **k: original(self, *a, **k))
        monkeypatch.setattr(runs, "checkpointer", MongoDBSaver(mongomock.MongoClient()))

    async def go():
        db = AsyncMongoMockClient()["t"]
        await seed(db)
        conv = {"_id": f"{saver}{approved}", "customer_id": "CUS-2"}
        await db.conversations.insert_one(dict(conv))
        model = ToolFake(disable_streaming=True,
                         plan=[Route(intent="cancel", next_agent="order"),
                               Route(intent="cancel", next_agent="finish")],
                         messages=iter([
                             AIMessage(content="", tool_calls=[{"name": "cancel_order",
                                       "args": {"order_id": "ORD-1004"}, "id": "1"}]),
                             AIMessage(content="needs approval"), AIMessage(content="reply")]))
        eid = await runs.start(db, lambda: model, conv, "cancel it")
        await asyncio.gather(*runs.tasks)
        execution = await db.executions.find_one({"_id": eid})
        assert execution["status"] == "awaiting_approval"
        tool = await db.execution_events.find_one({"execution_id": eid, "event_type": "tool_completed"})
        assert tool["status"] == "awaiting approval"
        assert (await db.orders.find_one({"_id": "ORD-1004"}))["order_status"] == "processing"
        await runs.resume(db, lambda: model, execution, approved)
        await asyncio.gather(*runs.tasks)
        assert (await db.orders.find_one({"_id": "ORD-1004"}))["order_status"] == expected
        assert (await db.executions.find_one({"_id": eid}))["status"] == "completed"
    asyncio.run(go())
