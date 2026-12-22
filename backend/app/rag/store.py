"""Load -> chunk -> embed -> store -> cosine search. Swap this class to change vector store."""
import io
import math
from pathlib import Path

from pypdf import PdfReader

from app.core.config import settings

KINDS = (".pdf", ".txt", ".md")


def get_embeddings():
    if settings.llm_provider == "ollama":
        from langchain_ollama import OllamaEmbeddings
        return OllamaEmbeddings(model=settings.embed_model, base_url=settings.ollama_url)
    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(model=settings.embed_model, api_key=settings.openai_api_key,
                            check_embedding_ctx_length=False)


def extract(name: str, data: bytes) -> str:
    if name.lower().endswith(".pdf"):
        try:
            return "\n\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        except Exception as exc:
            raise ValueError("Couldn't read this PDF. It may be damaged or encrypted.") from exc
    return data.decode("utf-8")


def chunk(text: str, size: int = 700, overlap: int = 100) -> list[str]:
    """Pack paragraphs up to size; split oversized ones with overlap."""
    chunks, current = [], ""
    for para in filter(None, (p.strip() for p in text.split("\n\n"))):
        if current and len(current) + len(para) > size:
            chunks.append(current)
            current = ""
        current = f"{current}\n\n{para}".strip()
        while len(current) > size:
            chunks.append(current[:size])
            current = current[size - overlap:]
    return chunks + [current] if current else chunks


def cosine(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / norm if norm else 0.0


class KnowledgeBase:
    def __init__(self, db, embedder=None):
        self.db, self._embedder = db, embedder

    @property
    def embedder(self):
        self._embedder = self._embedder or get_embeddings()
        return self._embedder

    async def ingest(self, name: str, data: bytes) -> int:
        name = Path(name).name
        if not name.lower().endswith(KINDS):
            raise ValueError("Only PDF, TXT and Markdown files are supported")
        parts = chunk(extract(name, data))
        if not parts:
            raise ValueError("No text found in the file")
        vectors = await self.embedder.aembed_documents(parts)  # fail before deleting
        await self.delete(name)
        await self.db.chunks.insert_many([
            {"_id": f"{name}:{i}", "document_id": name, "text": t, "vector": v,
             "model": settings.embed_model} for i, (t, v) in enumerate(zip(parts, vectors))])
        return len(parts)

    async def delete(self, document_id: str) -> int:
        return (await self.db.chunks.delete_many({"document_id": document_id})).deleted_count

    async def documents(self) -> list[dict]:
        counts: dict[str, int] = {}
        async for c in self.db.chunks.find({}, {"document_id": 1}):
            counts[c["document_id"]] = counts.get(c["document_id"], 0) + 1
        return [{"id": k, "chunks": v} for k, v in sorted(counts.items())]

    async def search(self, query: str, prefix: str = "", k: int = 3) -> list[dict]:
        q = await self.embedder.aembed_query(query)
        hits = [{"source": c["document_id"], "text": c["text"],
                 "score": round(cosine(q, c["vector"]), 3)}
                async for c in self.db.chunks.find({"model": settings.embed_model})
                if c["document_id"].startswith(prefix)]
        hits.sort(key=lambda h: h["score"], reverse=True)
        return [h for h in hits[:k] if h["score"] >= settings.min_score]

    async def seed(self, folder: Path) -> None:
        for path in sorted(folder.iterdir()):
            if not await self.db.chunks.find_one({"document_id": path.name, "model": settings.embed_model}):
                await self.ingest(path.name, path.read_bytes())
