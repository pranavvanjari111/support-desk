"""Runs the graph in the background and buffers events for SSE (single process)."""
import asyncio
import logging
import uuid
from datetime import datetime, timezone

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph.workflow import FALLBACK, build_graph

streams: dict[str, list[dict]] = {}  # execution_id -> events so far
busy: set[str] = set()               # conversation ids with a run in progress
tasks: set[asyncio.Task] = set()
checkpointer = InMemorySaver()  # main.py swaps in MongoDB


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


async def add_message(db, conversation_id: str, sender: str, content: str) -> dict:
    doc = {"_id": new_id("msg"), "conversation_id": conversation_id, "sender": sender,
           "content": content, "timestamp": now()}
    await db.messages.insert_one(doc)
    await db.conversations.update_one({"_id": conversation_id}, {"$set": {"updated_at": doc["timestamp"]}})
    return doc


async def start(db, model, conversation: dict, text: str) -> str:
    cid, eid = conversation["_id"], new_id("exec")
    busy.add(cid)  # before any await, so a double send can't slip through
    try:
        recent = db.messages.find({"conversation_id": cid}).sort("timestamp", -1).limit(10)
        history = [{"sender": m["sender"], "content": m["content"]} async for m in recent][::-1]
        await add_message(db, cid, "customer", text)
        if not history:
            await db.conversations.update_one({"_id": cid}, {"$set": {"title": text[:50]}})
        state = {"customer_id": conversation["customer_id"], "conversation_id": cid,
                 "user_message": text, "conversation_history": history}
        await db.executions.insert_one({"_id": eid, "conversation_id": cid, "status": "running",
                                        "customer_id": conversation["customer_id"],
                                        "user_message": text, "started_at": now()})
    except Exception:
        busy.discard(cid)
        raise
    streams[eid] = []
    spawn(run(db, model, eid, cid, state))
    return eid


def spawn(coro) -> None:
    task = asyncio.create_task(coro)
    tasks.add(task)
    task.add_done_callback(tasks.discard)


async def resume(db, model, execution: dict, approved: bool) -> None:
    eid, cid = execution["_id"], execution["conversation_id"]
    busy.add(cid)
    if eid not in streams:  # restarted while waiting
        streams[eid] = await db.execution_events.find(
            {"execution_id": eid}, {"_id": 0}).sort("timestamp", 1).to_list(500)
    spawn(run(db, model, eid, cid, Command(resume=approved)))


async def record(db, eid: str, cid: str, event: dict) -> None:
    doc = {"type": "activity", "event_id": new_id("evt"), "execution_id": eid,
           "conversation_id": cid, "timestamp": now(), **event}
    streams[eid].append(doc)
    try:
        await db.execution_events.insert_one({**doc, "_id": doc["event_id"]})
        if "intent" in event:
            await db.executions.update_one({"_id": eid}, {"$set": {"detected_intent": event["intent"]}})
        await db.executions.update_one({"_id": eid}, {"$addToSet": {"participating_agents": event["agent_name"]}})
    except Exception:
        logging.exception("Could not persist event")


async def run(db, model, eid: str, cid: str, payload) -> None:
    events, final, status = streams[eid], FALLBACK, "failed"
    if not isinstance(payload, Command):
        await record(db, eid, cid, {"event_type": "query_received", "agent_name": "supervisor",
                                    "message": "Customer query received", "status": "completed"})
    waiting = None
    try:
        async with asyncio.timeout(180):
            graph = build_graph(db, model(), checkpointer=checkpointer)
            config = {"configurable": {"thread_id": eid}, "recursion_limit": 30}
            async for mode, data in graph.astream(payload, config, stream_mode=["messages", "values", "custom"]):
                if mode == "values":
                    final = data.get("final_response", final)
                    status = "failed" if data.get("error_details") else "completed"
                elif mode == "custom":
                    await record(db, eid, cid, data)
                elif data[1].get("langgraph_node") == "respond" and data[0].text:
                    events.append({"type": "token", "text": str(data[0].text)})
            snapshot = await graph.aget_state(config)
            if snapshot.interrupts:
                waiting = snapshot.interrupts[0].value
    except Exception:
        logging.exception("Execution %s failed", eid)
        final, status = FALLBACK, "failed"
    if waiting:  # conversation stays locked until a decision arrives
        await db.executions.update_one({"_id": eid}, {"$set": {"status": "awaiting_approval"}})
        await record(db, eid, cid, {"event_type": "approval_requested", "agent_name": waiting["agent"],
                                    "message": "Awaiting human approval", "status": "awaiting approval",
                                    "input": waiting})
        return
    try:
        await add_message(db, cid, "assistant", final)
        await db.executions.update_one({"_id": eid}, {"$set": {
            "status": status, "final_response": final, "completed_at": now()}})
        await record(db, eid, cid, {"event_type": "execution_completed", "agent_name": "supervisor",
                                    "message": f"Execution {status}", "status": status})
    finally:
        events.append({"type": "done", "text": final, "status": status})
        busy.discard(cid)
