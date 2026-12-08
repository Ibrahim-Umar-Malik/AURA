from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import os, shutil
from app.auth.deps import require_admin
from app.database import get_db
from app.models.conversation import KnowledgeBase
from app.schemas.analytics import KnowledgeBaseResponse

router = APIRouter(prefix="/api/knowledge", tags=["Knowledge Base"], dependencies=[Depends(require_admin)])

UPLOAD_DIR = "./uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.get("/", response_model=list[KnowledgeBaseResponse])
async def list_documents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(KnowledgeBase))
    return result.scalars().all()


@router.post("/", response_model=KnowledgeBaseResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    category: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    name = os.path.basename(file.filename or "document.txt")
    if not name.lower().endswith((".txt", ".md", ".pdf")):
        raise HTTPException(status_code=400, detail="Upload a .txt, .md or .pdf file")
    file_path = os.path.join(UPLOAD_DIR, name)
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    from app.services.rag_service import _extract_text
    doc = KnowledgeBase(
        title=title,
        category=category,
        filePath=file_path,
        embeddingModel="all-MiniLM-L6-v2",
        chunkCount=0,
        content=_extract_text(file_path),   # kept in the DB so the index survives disk wipes
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    background_tasks.add_task(_ingest_document, doc.documentID, file_path)
    return doc


async def _ingest_document(doc_id: str, file_path: str):
    """FR-C06: extract text, chunk, embed, store in ChromaDB, then update DB."""
    import logging
    logger = logging.getLogger(__name__)
    try:
        from app.services.rag_service import get_ingester
        from app.database import AsyncSessionLocal
        from sqlalchemy import select

        # Fetch document metadata for title/category
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.documentID == doc_id)
            )
            doc = result.scalar_one_or_none()
            if not doc:
                logger.warning(f"_ingest_document: doc {doc_id} not found in DB")
                return
            title, category = doc.title, doc.category

        # Run blocking ChromaDB ingest in executor
        import asyncio
        ingester = get_ingester()
        chunk_count = await asyncio.get_event_loop().run_in_executor(
            None, ingester.ingest, doc_id, file_path, title, category
        )

        # Update chunkCount in DB
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(KnowledgeBase).where(KnowledgeBase.documentID == doc_id)
            )
            doc = result.scalar_one_or_none()
            if doc:
                doc.chunkCount = chunk_count
                await db.commit()

        logger.info(f"Ingestion complete: {chunk_count} chunks for doc {doc_id}")
    except Exception as e:
        logger.error(f"_ingest_document failed for {doc_id}: {e}")


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.documentID == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove chunks from ChromaDB
    try:
        from app.services.rag_service import get_ingester
        get_ingester().delete_document(doc_id)
    except Exception:
        pass  # ChromaDB not yet initialised — safe to continue

    await db.delete(doc)
    await db.commit()
    return {"message": "Document deleted", "doc_id": doc_id}
