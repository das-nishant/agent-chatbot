from fastapi import APIRouter, HTTPException, Query

from app.repository.knowledge_repository import knowledge_repository
from app.schemas.request import KnowledgeCreateRequest
from app.schemas.response import KnowledgeDocumentResponse

knowledge_router = APIRouter()


@knowledge_router.get("", response_model=list[KnowledgeDocumentResponse])
@knowledge_router.get("/", response_model=list[KnowledgeDocumentResponse], include_in_schema=False)
async def list_knowledge(limit: int = Query(default=100, ge=1, le=500)) -> list[KnowledgeDocumentResponse]:
    docs = knowledge_repository.list_all(limit=limit)
    return [KnowledgeDocumentResponse(**doc) for doc in docs]


@knowledge_router.post("", response_model=KnowledgeDocumentResponse, status_code=201)
@knowledge_router.post("/", response_model=KnowledgeDocumentResponse, status_code=201, include_in_schema=False)
async def add_knowledge(payload: KnowledgeCreateRequest) -> KnowledgeDocumentResponse:
    created = knowledge_repository.add(
        title=payload.title,
        content=payload.content,
        source=payload.source,
    )
    return KnowledgeDocumentResponse(**created)


@knowledge_router.delete("/{doc_id}")
async def delete_knowledge(doc_id: int) -> dict[str, bool]:
    deleted = knowledge_repository.remove(doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    return {"deleted": True}
