"""Retrieval quality check with real embeddings: python -m app.rag.check"""
import asyncio

from app.db.mongo import get_db
from app.rag.store import KnowledgeBase

CASES = [("Can I get my money back?", "policy_refund.md"),
         ("How do I call off a purchase?", "policy_cancellation.md"),
         ("When will my parcel arrive?", "policy_delivery.md"),
         ("My monitor broke after six months", "policy_warranty.md"),
         ("How long does the headphone battery last?", "product_catalog.md"),
         ("Which payment methods do you accept?", "faq.md")]


async def main():
    kb, passed = KnowledgeBase(get_db()), 0
    for question, expected in CASES:
        hits = await kb.search(question)
        ok = expected in [h["source"] for h in hits]
        passed += ok
        print("PASS" if ok else "FAIL", question, [(h["source"], h["score"]) for h in hits])
    print(f"{passed}/{len(CASES)}")


asyncio.run(main())
