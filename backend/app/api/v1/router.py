from fastapi import APIRouter

from .agent import agent_router
from .knowledge import knowledge_router
from .search import search_router

router = APIRouter()
router.include_router(search_router, prefix="/search", tags=["search"])
router.include_router(knowledge_router, prefix="/knowledge", tags=["knowledge"])
router.include_router(agent_router, prefix="/agent", tags=["agent"])
