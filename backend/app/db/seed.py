"""Idempotent demo data: upserts by _id, never overwrites later changes."""
from datetime import datetime, timezone

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)

CUSTOMERS = [("CUS-1", "Aarav Sharma"), ("CUS-2", "Priya Nair"), ("CUS-3", "Rohan Mehta")]

# order, customer, product, amount, order status, delivery status, cancellable
ORDERS = [
    ("ORD-1001", "CUS-1", "Wireless headphones", 4999, "shipped", "in_transit", False),
    ("ORD-1002", "CUS-1", "Mechanical keyboard", 3499, "processing", "not_shipped", True),
    ("ORD-1003", "CUS-1", "USB-C hub", 1999, "delivered", "delivered", False),
    ("ORD-1004", "CUS-2", "Smart watch", 8999, "processing", "delayed", True),
    ("ORD-1005", "CUS-2", "Laptop stand", 1499, "cancelled", "not_shipped", False),
    ("ORD-1006", "CUS-2", "Webcam", 2999, "delivered", "delivered", False),
    ("ORD-1007", "CUS-3", "Monitor", 12999, "shipped", "delayed", False),
    ("ORD-1008", "CUS-3", "Desk lamp", 1299, "placed", "not_shipped", True),
]
DUPLICATED = {"ORD-1002", "ORD-1007"}


def documents() -> dict[str, list[dict]]:
    customers = [{"_id": c, "name": n, "email": f"{n.split()[0].lower()}@example.com",
                  "phone": "0000000000", "created_at": NOW} for c, n in CUSTOMERS]
    orders, payments = [], []
    for no, cus, product, amount, status, delivery, cancellable in ORDERS:
        orders.append({"_id": no, "order_number": no, "customer_id": cus,
                       "products": [{"name": product, "quantity": 1}], "total_amount": amount,
                       "order_status": status, "delivery_status": delivery,
                       "tracking_number": f"TRK{no[-4:]}" if status in ("shipped", "delivered") else None,
                       "cancellation_eligible": cancellable, "created_at": NOW})
        for i in range(1, 3 if no in DUPLICATED else 2):
            payments.append({"_id": f"PAY-{no[-4:]}-{i}", "customer_id": cus, "order_id": no,
                             "transaction_id": f"TXN-{no[-4:]}-{i}", "amount": amount,
                             "payment_status": "success", "transaction_type": "charge",
                             "created_at": NOW})
    refunds = [{"_id": "REF-1", "customer_id": "CUS-2", "order_id": "ORD-1005",
                "payment_id": "PAY-1005-1", "amount": 1499, "reason": "Order cancelled",
                "status": "completed", "approval_status": "approved", "created_at": NOW},
               {"_id": "REF-2", "customer_id": "CUS-2", "order_id": "ORD-1006",
                "payment_id": "PAY-1006-1", "amount": 2999, "reason": "Changed my mind",
                "status": "rejected", "approval_status": "rejected", "created_at": NOW}]
    tickets = [{"_id": "TKT-1", "customer_id": "CUS-3", "conversation_id": None,
                "issue": "Monitor delivery delayed", "priority": "medium", "status": "open",
                "escalation_reason": "Customer asked for a person", "created_at": NOW},
               {"_id": "TKT-2", "customer_id": "CUS-1", "conversation_id": None,
                "issue": "USB-C hub not detected", "priority": "low", "status": "resolved",
                "escalation_reason": "Troubleshooting needed", "created_at": NOW}]
    return {"customers": customers, "orders": orders, "payments": payments,
            "refund_requests": refunds, "support_tickets": tickets}


async def seed(db) -> None:
    for name, docs in documents().items():
        for doc in docs:
            await db[name].update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
    for name in ("orders", "payments", "refund_requests", "support_tickets"):
        await db[name].create_index("customer_id")
    await db.payments.create_index("transaction_id", unique=True)
