from fastapi import APIRouter, Depends, HTTPException, UploadFile

from app.db.mongo import get_db
from app.rag.store import KnowledgeBase

router = APIRouter(prefix="/api/knowledge")
LIMIT = 5 * 1024 * 1024


def get_kb(db=Depends(get_db)):
    return KnowledgeBase(db)


@router.post("/upload", status_code=201)
async def upload(file: UploadFile, kb=Depends(get_kb)):
    data = await file.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise HTTPException(413, "File is larger than 5 MB")
    try:
        return {"id": file.filename, "chunks": await kb.ingest(file.filename, data)}
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/documents")
async def documents(kb=Depends(get_kb)):
    return await kb.documents()


@router.delete("/documents/{document_id}", status_code=204)
async def delete(document_id: str, kb=Depends(get_kb)):
    if not await kb.delete(document_id):
        raise HTTPException(404, "Document not found")
