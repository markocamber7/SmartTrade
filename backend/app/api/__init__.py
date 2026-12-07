from fastapi import APIRouter

from app.api import (
    admin,
    agents,
    backtest,
    council,
    desk,
    export,
    health,
    hunt,
    investments,
    knowledge,
    market,
    me,
    mt5,
    news_desk,
    notifications,
    opportunities,
    portfolio,
    quant,
    strategies,
    system,
    tools,
    trading,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(me.router)
router.include_router(admin.router)
router.include_router(agents.router)
router.include_router(hunt.router)
router.include_router(hunt.news_router)
router.include_router(hunt.qt_router)
router.include_router(hunt.donchian_router)
router.include_router(hunt.orderflow_router)
router.include_router(hunt.carry_router)
router.include_router(council.router)
router.include_router(market.router)
router.include_router(notifications.router)
router.include_router(trading.router)
router.include_router(investments.router)
router.include_router(portfolio.router)
router.include_router(desk.router)
router.include_router(news_desk.router)
router.include_router(tools.router)
router.include_router(opportunities.router)
router.include_router(backtest.router)
router.include_router(knowledge.router)
router.include_router(quant.router)
router.include_router(strategies.router)
router.include_router(strategies.ch_router)
router.include_router(system.router)
router.include_router(export.router)
router.include_router(mt5.router)
router.include_router(quant.fa_router)
