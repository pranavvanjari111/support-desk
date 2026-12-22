import asyncio

from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app.db.mongo import get_db
from app.db.seed import seed
from app.main import app


def test_seed_and_customer_api():
    db = AsyncMongoMockClient()["t"]

    async def run():
        await seed(db)
        await seed(db)
        return await db.orders.count_documents({}), await db.payments.count_documents({})

    assert asyncio.run(run()) == (8, 10)
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)
    assert len(client.get("/api/demo/customers").json()) == 3
    assert client.post("/api/demo/select-customer", json={"customer_id": "x"}).status_code == 404
