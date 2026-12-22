"""Run the scenarios against your real model on a throwaway in-memory database:
python -m app.evaluate"""
import asyncio
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from mongomock_motor import AsyncMongoMockClient

from app.core.llm import get_model
from app.db.seed import seed
from app.graph.workflow import build_graph
from app.rag.store import KnowledgeBase
from app.scenarios import SCENARIOS


async def main():
    passed = 0
    for i, (customer, message, agents, tools) in enumerate(SCENARIOS):
        db = AsyncMongoMockClient()["eval"]
        await seed(db)
        await KnowledgeBase(db).seed(Path(__file__).parent.parent / "knowledge")
        graph = build_graph(db, get_model(), checkpointer=InMemorySaver())
        out = await graph.ainvoke({"customer_id": customer, "conversation_id": f"e{i}",
                                   "user_message": message}, {"configurable": {"thread_id": str(i)}})
        used_agents = {r["agent"] for r in out.get("agent_results", [])}
        used_tools = {t["tool"] for t in out.get("tool_results", [])}
        ok = agents <= used_agents and tools <= used_tools and not out.get("error_details")
        passed += ok
        print("PASS" if ok else "FAIL", message, sorted(used_agents), sorted(used_tools))
    print(f"{passed}/{len(SCENARIOS)}")


asyncio.run(main())
