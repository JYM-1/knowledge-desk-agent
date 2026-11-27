from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from app.config import settings
from app.core import rag
from app.schemas import TextDocRequest
from app.utils import safe_filename

router = APIRouter(tags=["知识库"])

MAX_UPLOAD_BYTES = 8 * 1024 * 1024


@router.get("/knowledge/documents")
def documents():
    return {"documents": rag.list_documents(), "stats": rag.knowledge_stats()}


@router.post("/knowledge/text")
def add_text(payload: TextDocRequest):
    try:
        result = rag.ingest_text(
            title=payload.title,
            content=payload.content,
            category=payload.category,
            source="manual://text",
            version=payload.version,
            owner=payload.owner,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "document": result}


@router.post("/knowledge/upload")
def upload(file: UploadFile = File(...)):
    filename = file.filename or "document.md"
    suffix = Path(filename).suffix.lower()
    if suffix not in rag.SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"仅支持 {', '.join(sorted(rag.SUPPORTED_EXTENSIONS))}")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 8MB 限制")
    if not content:
        raise HTTPException(status_code=400, detail="文件为空")
    target = settings.uploads_dir / f"{uuid.uuid4().hex[:8]}_{safe_filename(filename)}"
    target.write_bytes(content)
    try:
        result = rag.ingest_file(target, original_name=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "document": result}


@router.delete("/knowledge/documents/{doc_id}")
def delete_document(doc_id: str):
    if not rag.delete_document(doc_id):
        raise HTTPException(status_code=404, detail="文档不存在")
    return {"ok": True}


@router.post("/knowledge/reindex")
def reindex():
    results = rag.ingest_docs_dir(force=True)
    return {"ok": True, "ingested": results, "stats": rag.knowledge_stats()}


@router.get("/knowledge/search")
def search(q: str = Query(min_length=2, max_length=200), top_k: int = Query(default=5, ge=1, le=10)):
    result = rag.retrieve(q, top_k=top_k)
    return result
