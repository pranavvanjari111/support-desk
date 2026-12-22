import asyncio
import json

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.llm import get_model
from app.db.mongo import get_db
from app.services import runs

router = APIRouter(prefix="/api")


class NewConversation(BaseModel):
    customer_id: str


class Chat(BaseModel):
    conversation_id: str
    customer_id: str
    message: str = Field(min_length=1, max_length=2000)


def model_factory():
    return get_model


async def fetch(db, collection: str, key: str) -> dict:
    doc = await db[collection].find_one({"_id": key})
    if not doc:
        raise HTTPException(404, "Not found")
    return doc


@router.post("/conversations", status_code=201)
async def create(body: NewConversation, db=Depends(get_db)):
    await fetch(db, "customers", body.customer_id)
    doc = {"_id": runs.new_id("conv"), "customer_id": body.customer_id, "title": "New conversation",
           "status": "open", "created_at": runs.now(), "updated_at": runs.now()}
    await db.conversations.insert_one(doc)
    return doc


@router.get("/conversations")
async def conversations(customer_id: str, db=Depends(get_db)):
    return await db.conversations.find({"customer_id": customer_id}).sort("updated_at", -1).to_list(20)


@router.get("/conversations/{key}")
async def conversation(key: str, db=Depends(get_db)):
    return await fetch(db, "conversations", key)


@router.get("/conversations/{key}/messages")
async def messages(key: str, db=Depends(get_db)):
    return await db.messages.find({"conversation_id": key}).sort("timestamp", 1).to_list(500)


@router.post("/chat", status_code=202)
async def chat(body: Chat, db=Depends(get_db), model=Depends(model_factory)):
    conv = await fetch(db, "conversations", body.conversation_id)
    if conv["customer_id"] != body.customer_id:
        raise HTTPException(404, "Not found")
    waiting = await db.executions.find_one({"conversation_id": conv["_id"], "status": "awaiting_approval"})
    if waiting or conv["_id"] in runs.busy:
        raise HTTPException(409, "Still answering the previous message")
    return {"execution_id": await runs.start(db, model, conv, body.message)}


@router.get("/executions/{key}")
async def execution(key: str, db=Depends(get_db)):
    return await fetch(db, "executions", key)


async def stored_events(db, key: str) -> list[dict]:
    return await db.execution_events.find({"execution_id": key}, {"_id": 0}).sort("timestamp", 1).to_list(500)


async def decide(key: str, approved: bool, db, model):
    execution = await db.executions.find_one_and_update(  # only the first click wins
        {"_id": key, "status": "awaiting_approval"}, {"$set": {"status": "running"}})
    if not execution:
        raise HTTPException(409, "Nothing is awaiting approval")
    await runs.resume(db, model, execution, approved)
    return {"status": "resumed"}


@router.post("/executions/{key}/approve", status_code=202)
async def approve(key: str, db=Depends(get_db), model=Depends(model_factory)):
    return await decide(key, True, db, model)


@router.post("/executions/{key}/reject", status_code=202)
async def reject(key: str, db=Depends(get_db), model=Depends(model_factory)):
    return await decide(key, False, db, model)


@router.get("/executions/{key}/events")
async def execution_events(key: str, db=Depends(get_db)):
    await fetch(db, "executions", key)
    return await stored_events(db, key)


@router.get("/conversations/{key}/executions")
async def executions(key: str, db=Depends(get_db)):
    return await db.executions.find({"conversation_id": key}).sort("started_at", -1).to_list(50)


@router.get("/executions/{key}/stream")
async def stream(key: str, db=Depends(get_db), last_event_id: int = Header(0)):
    events = runs.streams.get(key)
    if events is None:  # server restarted: replay what was stored
        doc = await fetch(db, "executions", key)
        events = await stored_events(db, key)
        if doc["status"] == "awaiting_approval":
            events = runs.streams.setdefault(key, events)
        else:
            events.append({"type": "done", "text": doc.get("final_response", ""), "status": doc["status"]})
        last_event_id = 0

    async def generate():
        sent, idle = last_event_id, 0
        while True:
            while sent < len(events):
                event = events[sent]
                sent += 1
                yield f"id: {sent}\ndata: {json.dumps(event)}\n\n"
                if event["type"] == "done":
                    return
            await asyncio.sleep(0.05)
            idle += 1
            if idle % 300 == 0:
                yield ": keep-alive\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
