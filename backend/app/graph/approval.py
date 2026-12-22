"""Pauses the graph for a human, then performs or rejects ONE pending action."""
from langgraph.config import get_stream_writer
from langgraph.types import interrupt

from app.events.emit import emit
from app.tools.support import cancel


def approval_node(db):
    async def node(state: dict):
        action, *rest = state["pending"]
        approved = interrupt(action)  # nothing with side effects may go above this line
        if action["type"] == "cancel_order":
            done = bool(approved) and await cancel(db, state["customer_id"], action["order_id"]) is not None
            outcome = ("Order cancelled" if done else
                       "Cancellation failed; nothing changed" if approved else "Cancellation rejected")
        else:
            status = "completed" if approved else "rejected"
            res = await db.refund_requests.update_one(
                {"_id": action["refund_id"], "status": "pending"},
                {"$set": {"status": status, "approval_status": "approved" if approved else "rejected"}})
            done = bool(approved) and res.modified_count == 1
            outcome = ("Simulated refund completed" if done else
                       "Refund failed" if approved else "Refund rejected")
        emit(get_stream_writer(), "approval_completed", action["agent"], outcome,
             "failed" if approved and not done else "completed")
        return {"pending": rest, "agent_results": [{"agent": "human_approval", "action": action,
                                                    "approved": bool(approved), "result": outcome}]}
    return node
