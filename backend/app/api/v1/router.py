"""
Central router for API v1. Aggregates all modular sub-routers.
"""

from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.leads import router as leads_router
from app.api.v1.organisations import router as organisations_router
from app.api.v1.projects import router as projects_router
from app.api.v1.qualifications import router as qualifications_router

api_v1_router = APIRouter()

api_v1_router.include_router(auth_router)
api_v1_router.include_router(organisations_router)
api_v1_router.include_router(projects_router)
api_v1_router.include_router(leads_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(conversations_router)
api_v1_router.include_router(qualifications_router)
