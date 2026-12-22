import asyncio

import pytest
from mongomock_motor import AsyncMongoMockClient

from app.rag.store import KnowledgeBase, chunk
from tests.fakes import Words


def test_ingest_search_delete():
    async def run():
        kb = KnowledgeBase(AsyncMongoMockClient()["t"], Words())
        await kb.ingest("policy_refund.md", b"refund rules")
        await kb.ingest("product_a.txt", b"battery life")
        await kb.ingest("product_a.txt", b"battery life")
        assert len(await kb.documents()) == 2
        assert (await kb.search("refund"))[0]["source"] == "policy_refund.md"
        assert await kb.search("refund", "product_") == []
        assert await kb.search("unrelated") == []
        assert await kb.delete("product_a.txt") == 1
        with pytest.raises(ValueError):
            await kb.ingest("x.exe", b"no")
    asyncio.run(run())


def test_long_text_is_split():
    parts = chunk("a" * 2000)
    assert len(parts) > 2 and max(map(len, parts)) <= 700


def test_damaged_pdf_is_a_clean_error():
    with pytest.raises(ValueError):
        asyncio.run(KnowledgeBase(AsyncMongoMockClient()["t"], Words()).ingest("bad.pdf", b"not a pdf"))
