import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import chat, knowledge
from app.api.routes import router
from app.core.config import settings
from app.core.security import Security
from app.db.mongo import get_db
from app.db.seed import seed
from app.services import runs
from app.rag.store import KnowledgeBase


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment == "production" and len(settings.app_password) < 12:
        raise RuntimeError("Set APP_PASSWORD (12+ characters) in production")
    runs.checkpointer = MongoDBSaver(MongoClient(settings.mongo_uri), db_name=settings.mongo_db)
    try:
        await seed(get_db())
        await get_db().execution_events.create_index("execution_id")
        await get_db().executions.update_many({"status": "running"}, {"$set": {"status": "failed"}})
    except Exception:
        logging.exception("Seeding failed. Is MongoDB running? Restart once it is.")
    try:
        await KnowledgeBase(get_db()).seed(Path(__file__).parent.parent / "knowledge")
    except Exception:
        logging.exception("Knowledge ingestion failed. Check the embedding settings.")
    yield


app = FastAPI(title="Support agents", lifespan=lifespan)
app.add_middleware(Security)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(PyMongoError)
async def database_error(_, exc):
    logging.error("Database error: %s", exc)
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


app.include_router(router)
app.include_router(knowledge.router)
app.include_router(chat.router)

static = Path(__file__).parent.parent / "static"  # built frontend, present in the production image
if static.is_dir():
    app.mount("/", StaticFiles(directory=static, html=True))
