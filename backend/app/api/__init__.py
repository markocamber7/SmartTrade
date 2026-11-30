from fastapi import APIRouter

from app.api import health, me

router = APIRouter()
router.include_router(health.router)
router.include_router(me.router)
