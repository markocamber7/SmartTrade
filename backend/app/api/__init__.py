from fastapi import APIRouter

from app.api import health, investments, market, me, notifications, trading

router = APIRouter()
router.include_router(health.router)
router.include_router(me.router)
router.include_router(market.router)
router.include_router(notifications.router)
router.include_router(trading.router)
router.include_router(investments.router)
