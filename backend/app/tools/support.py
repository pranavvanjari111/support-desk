"""Business tools. customer_id is bound here, so the LLM can never choose it."""
import logging
from datetime import datetime, timezone
from typing import Literal

from langchain_core.tools import tool
from pymongo import ReturnDocument

from app.core.config import settings
from app.rag.store import KnowledgeBase

MISSING = {"error": "Not found for this customer"}


def clean(doc: dict) -> dict:
    return {k: str(v) if isinstance(v, datetime) else v for k, v in doc.items()}


async def cancel(db, customer_id: str, order_id: str) -> dict | None:
    """Atomic: changes the order only if it is still eligible."""
    return await db.orders.find_one_and_update(
        {"_id": order_id, "customer_id": customer_id, "cancellation_eligible": True,
         "order_status": {"$in": ["placed", "processing"]}},
        {"$set": {"order_status": "cancelled", "cancellation_eligible": False}},
        return_document=ReturnDocument.AFTER)


def needs_approval(**action) -> dict:
    return {"status": "approval_required", "note": "Nothing has been executed yet", "action": action}


def build_tools(db, customer_id: str, conversation_id: str, kb=None) -> dict[str, list]:
    mine = {"customer_id": customer_id}

    async def many(name: str, query: dict) -> list[dict]:
        return [clean(d) async for d in db[name].find({**query, **mine})]

    async def one(name: str, key: str) -> dict:
        doc = await db[name].find_one({"_id": key, **mine})
        return clean(doc) if doc else MISSING

    kb = kb or KnowledgeBase(db)

    async def lookup(query: str, prefix: str = "") -> list[dict] | dict:
        try:
            return await kb.search(query, prefix) or {"error": "No relevant information found"}
        except Exception:
            logging.exception("Retrieval failed")
            return {"error": "Knowledge base unavailable"}

    async def eligibility(payment_id: str) -> tuple[dict | None, str]:
        pay = await db.payments.find_one({"_id": payment_id, **mine, "payment_status": "success"})
        if not pay:
            return None, MISSING["error"]
        charges = await many("payments", {"order_id": pay["order_id"], "payment_status": "success"})
        refunds = await many("refund_requests", {"order_id": pay["order_id"]})
        order = await db.orders.find_one({"_id": pay["order_id"], **mine})
        allowed = len(charges) - 1 + bool(order and order["order_status"] == "cancelled")
        if any(r["payment_id"] == payment_id for r in refunds):
            return pay, "A refund request already exists for this payment"
        if len([r for r in refunds if r["status"] != "rejected"]) >= allowed:
            return pay, "Not eligible for a refund"
        return pay, ""

    @tool
    async def check_order_status(order_id: str) -> dict:
        """Quick order and delivery status."""
        order = await one("orders", order_id)
        return order if "error" in order else {k: order[k] for k in ("_id", "order_status", "delivery_status")}

    @tool
    async def check_payment_status(order_id: str) -> dict:
        """Payment status for an order, flagging duplicate charges."""
        rows = await many("payments", {"order_id": order_id})
        if not rows:
            return MISSING
        return {"statuses": {r["_id"]: r["payment_status"] for r in rows},
                "duplicate": sum(r["payment_status"] == "success" for r in rows) > 1}

    @tool
    async def check_refund_eligibility(payment_id: str) -> dict:
        """Check whether a payment can be refunded, without requesting it."""
        _, problem = await eligibility(payment_id)
        return {"eligible": not problem, "reason": problem or "Eligible, needs human approval"}

    @tool
    async def escalate_to_human(ticket_id: str) -> dict:
        """Hand this conversation to a human, after creating a ticket."""
        ticket = await one("support_tickets", ticket_id)
        if "error" in ticket:
            return ticket
        await db.conversations.update_one({"_id": conversation_id, **mine}, {"$set": {"status": "escalated"}})
        return {"ticket_id": ticket_id, "conversation_status": "escalated"}

    @tool
    async def search_knowledge_base(query: str):
        """Search all company documents, including FAQs."""
        return await lookup(query)

    @tool
    async def retrieve_policy(query: str):
        """Search refund, cancellation, delivery and warranty policies."""
        return await lookup(query, "policy_")

    @tool
    async def search_product_information(query: str):
        """Search product descriptions."""
        return await lookup(query, "product_")

    @tool
    async def get_customer_orders() -> list[dict]:
        """List the customer's orders."""
        return await many("orders", {})

    @tool
    async def get_order_details(order_id: str) -> dict:
        """Get one order, including status, delivery and cancellation eligibility."""
        return await one("orders", order_id)

    @tool
    async def cancel_order(order_id: str) -> dict:
        """Cancel an eligible, unshipped order. Expensive orders wait for human approval."""
        order = await db.orders.find_one({"_id": order_id, **mine})
        if (order and order["cancellation_eligible"] and order["order_status"] in ("placed", "processing")
                and order["total_amount"] > settings.approval_limit):
            return needs_approval(type="cancel_order", agent="order", order_id=order_id,
                                  amount=order["total_amount"])
        doc = await cancel(db, customer_id, order_id)
        return clean(doc) if doc else {"error": "Order not found or not eligible. Nothing changed."}

    @tool
    async def get_payment_details(order_id: str) -> list[dict]:
        """List charges for an order. More than one successful charge means a duplicate."""
        return await many("payments", {"order_id": order_id})

    @tool
    async def get_refund_status(order_id: str) -> list[dict]:
        """List refund requests for an order."""
        return await many("refund_requests", {"order_id": order_id})

    @tool
    async def create_refund_request(payment_id: str, reason: str) -> dict:
        """Request a refund for one payment. It stays pending until an admin approves."""
        pay, problem = await eligibility(payment_id)
        if problem:
            return {"error": problem}
        key = f"REF-{payment_id}"
        await db.refund_requests.update_one({"_id": key}, {"$setOnInsert": {
            **mine, "order_id": pay["order_id"], "payment_id": payment_id,
            "amount": pay["amount"], "reason": reason, "status": "pending",
            "approval_status": "awaiting", "created_at": datetime.now(timezone.utc)}}, upsert=True)
        return needs_approval(type="refund", agent="payment", order_id=pay["order_id"],
                              amount=pay["amount"], refund_id=key, reason=reason)

    @tool
    async def create_support_ticket(issue: str, priority: Literal["low", "medium", "high"],
                                    escalation_reason: str) -> dict:
        """Hand the issue to a human by creating a ticket."""
        key = f"TKT-{conversation_id}"
        await db.support_tickets.update_one({"_id": key}, {"$setOnInsert": {
            **mine, "conversation_id": conversation_id, "issue": issue, "priority": priority,
            "status": "open", "escalation_reason": escalation_reason,
            "created_at": datetime.now(timezone.utc)}}, upsert=True)
        return await one("support_tickets", key)

    @tool
    async def get_ticket_details(ticket_id: str) -> dict:
        """Get a support ticket."""
        return await one("support_tickets", ticket_id)

    return {"knowledge": [search_knowledge_base, retrieve_policy, search_product_information],
            "order": [get_customer_orders, get_order_details, check_order_status, cancel_order],
            "payment": [get_payment_details, check_payment_status, check_refund_eligibility, get_refund_status, create_refund_request],
            "escalation": [create_support_ticket, get_ticket_details, escalate_to_human]}
