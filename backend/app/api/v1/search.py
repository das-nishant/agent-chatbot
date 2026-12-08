from fastapi import APIRouter, HTTPException, Query

from app.repository.usage_repository import usage_repository
from app.schemas.request import SearchRequest
from app.schemas.response import SearchResponse
from app.services.search_service import search_service

search_router = APIRouter()


@search_router.get("", response_model=SearchResponse)
@search_router.get("/", response_model=SearchResponse, include_in_schema=False)
async def search_get(
    query: str = Query(..., min_length=1, description="Search query string"),
    limit: int = Query(default=5, ge=1, le=20),
    include_web: bool = Query(default=False),
) -> SearchResponse:
    cleaned_query = query.strip()
    if not cleaned_query:
        raise HTTPException(status_code=422, detail="Query must not be blank")
    result = await search_service.search(query=cleaned_query, limit=limit, include_web=include_web)
    usage_repository.record({"metric": "search", "detail": cleaned_query})
    return SearchResponse(query=cleaned_query, results=result["hits"], total=result["total"])


@search_router.post("", response_model=SearchResponse)
@search_router.post("/", response_model=SearchResponse, include_in_schema=False)
async def search_post(payload: SearchRequest) -> SearchResponse:
    result = await search_service.search(
        query=payload.query,
        limit=payload.limit,
        include_web=payload.include_web,
    )
    usage_repository.record({"metric": "search", "detail": payload.query})
    return SearchResponse(query=payload.query, results=result["hits"], total=result["total"])
