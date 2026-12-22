"""python -m app.cli CUS-1 "Where is my order ORD-1001?" """
import asyncio
import sys
import uuid

from langgraph.checkpoint.memory import InMemorySaver

from app.core.llm import get_model
from app.db.mongo import get_db
from app.graph.workflow import build_graph


async def main(customer: str, message: str):
    graph = build_graph(get_db(), get_model(), checkpointer=InMemorySaver())
    state = {"customer_id": customer, "conversation_id": uuid.uuid4().hex[:8], "user_message": message}
    async for step in graph.astream(state, {"configurable": {"thread_id": "cli"}}):
        print(step, "\n")


asyncio.run(main(*sys.argv[1:3]))
