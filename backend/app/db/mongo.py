from motor.motor_asyncio import AsyncIOMotorClient

from app.core.config import settings

client = AsyncIOMotorClient(settings.mongo_uri, serverSelectionTimeoutMS=10000)


def get_db():
    return client[settings.mongo_db]
