from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db.mongo import get_db

router = APIRouter(prefix="/api")


class SelectCustomer(BaseModel):
    customer_id: str


def view(doc: dict) -> dict:
    return {"id": doc["_id"], "name": doc["name"], "email": doc["email"]}


@router.get("/health")
async def health(db=Depends(get_db)):
    try:
        await db.command("ping")
    except Exception:
        raise HTTPException(503, "Database unavailable")
    return {"status": "ok"}


@router.get("/demo/customers")
async def customers(db=Depends(get_db)):
    return [view(d) async for d in db.customers.find().sort("_id")]


@router.post("/demo/select-customer")
async def select(body: SelectCustomer, db=Depends(get_db)):
    doc = await db.customers.find_one({"_id": body.customer_id})
    if not doc:
        raise HTTPException(404, "Customer not found")
    return view(doc)
