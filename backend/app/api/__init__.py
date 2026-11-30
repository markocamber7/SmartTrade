from fastapi import APIRouter

from app.api import health, market, me

router = APIRouter()
router.include_router(health.router)
router.include_router(me.router)
router.include_router(market.router)
