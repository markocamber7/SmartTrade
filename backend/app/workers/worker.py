"""arq worker: periodic jobs (quotes, news, trading engine, scanner, DCA reminders)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import session_factory


def _run_sync(fn_path: str) -> Any:
    module_name, fn_name = fn_path.rsplit(".", 1)
    import importlib

    fn = getattr(importlib.import_module(module_name), fn_name)
    with session_factory()() as db:
        return fn(db)


async def _job(fn_path: str) -> Any:
    from app.services import ops

    name = next((k for k, v in JOBS.items() if v == fn_path), fn_path)
    t0 = time.monotonic()
    try:
        res = await asyncio.to_thread(_run_sync, fn_path)
    except Exception as exc:  # keep the worker alive; errors are logged and shown on /sustav
        print(f"[worker] {fn_path} failed: {exc!r}")
        _safe(ops.record, name, False, time.monotonic() - t0, repr(exc))
        return None
    _safe(ops.record, name, True, time.monotonic() - t0)
    return res


def _safe(fn, *args) -> None:
    try:
        fn(*args)
    except Exception as exc:  # health bookkeeping must never break a job
        print(f"[worker] health record failed: {exc!r}")


async def startup(ctx: dict) -> None:
    from app.services import ops

    _safe(ops.mark_started)


JOBS: dict[str, str] = {}


def register(name: str, fn_path: str) -> None:
    JOBS[name] = fn_path


register("refresh_quotes", "app.services.market.refresh_watchlist_candles")
register("refresh_news", "app.services.news.refresh_news_and_notify")
register("run_trading_engine", "app.services.trading.run_live_engine")
register("run_scanner", "app.services.scanner.run_scanner_and_notify")
register("dca_reminders", "app.services.portfolio.send_dca_reminders")
register("trend_refresh", "app.services.trend.refresh_and_notify")
register("crypto_trend", "app.services.crypto_trend.run_and_notify")
register("forward_test", "app.services.forward.run_daily")
register("trend_h4", "app.services.trend_h4.run_and_notify")
register("rsi2_index", "app.services.rsi2_index.run_and_notify")
register("orb5_paper", "app.services.orb5_paper.run_and_notify")
register("paper217", "app.services.paper217.run_and_notify")
register("ict_live", "app.services.ict_live.run")
register("dvol_stretch", "app.services.dvol_stretch.run_and_notify")
register("supertrend_1h", "app.services.supertrend_1h.run_and_notify")
register("tsmom_weekly", "app.services.tsmom_weekly.run_and_notify")
register("index_vrp", "app.services.index_vrp.run_and_notify")
register("night_hunt", "app.services.night_hunt.run_and_notify")
register("vol_forecast", "app.services.vol_forecast.run")
register("strategy_hunt", "app.services.hunt.job")
register("hunt_track", "app.services.hunt.track_only")
register("council", "app.services.council.run")
register("news_bot", "app.services.news_bot.run")
register("qt_bot", "app.services.qt_bot.run")
register("donchian_ref", "app.services.donchian_ref.run_and_notify")
register("funding_carry", "app.services.funding_carry.run_and_notify")
register("orderflow_e", "app.services.orderflow44.job")
register("news_desk", "app.services.news_desk.run")
register("price_alerts", "app.services.tools.run_alerts")
register("congress", "app.services.congress.refresh")
register("opportunities", "app.services.opportunities.run")
register("warm_queue", "app.services.market.process_warm_queue")
register("kb_nightly", "app.services.knowledge.nightly")
register("kb_queue", "app.services.knowledge.process_queue")
register("kb_report", "app.services.knowledge.morning_report")
register("fa_live", "app.services.fundamental.job_live")
register("fa_weekly", "app.services.fundamental.job_weekly")
register("presjek", "app.services.presjek.job")
register("user_strategies", "app.services.user_signals.run_all")
register("ops_check", "app.services.ops.check")
register("backup", "app.services.ops.job_backup")
register("agent_desk", "app.services.agents.run")
register("agent_eval", "app.services.agents.job_evaluate")
register("weekly_report", "app.services.weekly.job")


async def refresh_quotes(ctx: dict) -> Any:
    return await _job(JOBS["refresh_quotes"])


async def refresh_news(ctx: dict) -> Any:
    return await _job(JOBS["refresh_news"])


async def run_trading_engine(ctx: dict) -> Any:
    return await _job(JOBS["run_trading_engine"])


async def run_scanner(ctx: dict) -> Any:
    return await _job(JOBS["run_scanner"])


async def trend_refresh(ctx: dict) -> Any:
    return await _job(JOBS["trend_refresh"])


async def crypto_trend(ctx: dict) -> Any:
    return await _job(JOBS["crypto_trend"])


async def forward_test(ctx: dict) -> Any:
    return await _job(JOBS["forward_test"])


async def trend_h4(ctx: dict) -> Any:
    return await _job(JOBS["trend_h4"])


async def rsi2_index(ctx: dict) -> Any:
    return await _job(JOBS["rsi2_index"])


async def orb5_paper(ctx: dict) -> Any:
    return await _job(JOBS["orb5_paper"])


async def paper217(ctx: dict) -> Any:
    return await _job(JOBS["paper217"])


async def ict_live(ctx: dict) -> Any:
    return await _job(JOBS["ict_live"])


async def dvol_stretch(ctx: dict) -> Any:
    return await _job(JOBS["dvol_stretch"])


async def supertrend_1h(ctx: dict) -> Any:
    return await _job(JOBS["supertrend_1h"])


async def tsmom_weekly(ctx: dict) -> Any:
    return await _job(JOBS["tsmom_weekly"])


async def index_vrp(ctx: dict) -> Any:
    return await _job(JOBS["index_vrp"])


async def night_hunt(ctx: dict) -> Any:
    return await _job(JOBS["night_hunt"])


async def vol_forecast(ctx: dict) -> Any:
    return await _job(JOBS["vol_forecast"])


async def strategy_hunt(ctx: dict) -> Any:
    return await _job(JOBS["strategy_hunt"])


async def hunt_track(ctx: dict) -> Any:
    return await _job(JOBS["hunt_track"])


async def qt_bot(ctx: dict) -> Any:
    return await _job(JOBS["qt_bot"])


async def donchian_ref(ctx: dict) -> Any:
    return await _job(JOBS["donchian_ref"])


async def funding_carry(ctx: dict) -> Any:
    return await _job(JOBS["funding_carry"])


async def orderflow_e(ctx: dict) -> Any:
    return await _job(JOBS["orderflow_e"])


async def news_bot(ctx: dict) -> Any:
    return await _job(JOBS["news_bot"])


async def council(ctx: dict) -> Any:
    return await _job(JOBS["council"])


async def agent_desk(ctx: dict) -> Any:
    return await _job(JOBS["agent_desk"])


async def agent_eval(ctx: dict) -> Any:
    return await _job(JOBS["agent_eval"])


async def news_desk(ctx: dict) -> Any:
    return await _job(JOBS["news_desk"])


async def price_alerts(ctx: dict) -> Any:
    return await _job(JOBS["price_alerts"])


async def congress(ctx: dict) -> Any:
    return await _job(JOBS["congress"])


async def opportunities(ctx: dict) -> Any:
    return await _job(JOBS["opportunities"])


async def warm_queue(ctx: dict) -> Any:
    return await _job(JOBS["warm_queue"])


async def kb_nightly(ctx: dict) -> Any:
    return await _job(JOBS["kb_nightly"])


async def kb_queue(ctx: dict) -> Any:
    return await _job(JOBS["kb_queue"])


async def kb_report(ctx: dict) -> Any:
    return await _job(JOBS["kb_report"])


async def fa_live(ctx: dict) -> Any:
    return await _job(JOBS["fa_live"])


async def fa_weekly(ctx: dict) -> Any:
    return await _job(JOBS["fa_weekly"])


async def presjek(ctx: dict) -> Any:
    return await _job(JOBS["presjek"])


async def user_strategies(ctx: dict) -> Any:
    return await _job(JOBS["user_strategies"])


async def ops_check(ctx: dict) -> Any:
    return await _job(JOBS["ops_check"])


async def backup(ctx: dict) -> Any:
    return await _job(JOBS["backup"])


async def weekly_report(ctx: dict) -> Any:
    return await _job(JOBS["weekly_report"])


async def dca_reminders(ctx: dict) -> Any:
    return await _job(JOBS["dca_reminders"])


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    job_timeout = 1800  # first fill of a rate-limited source (Twelve Data, 8 calls/min) can take several minutes
    max_jobs = 6
    functions = [
        refresh_quotes,
        refresh_news,
        run_trading_engine,
        run_scanner,
        dca_reminders,
        trend_refresh,
        crypto_trend,
        trend_h4,
        rsi2_index,
        orb5_paper,
        paper217,
        ict_live,
        dvol_stretch,
        supertrend_1h,
        tsmom_weekly,
        index_vrp,
        night_hunt,
        vol_forecast,
        strategy_hunt,
        hunt_track,
        council,
        news_bot,
        qt_bot,
        donchian_ref,
        funding_carry,
        orderflow_e,
        news_desk,
        price_alerts,
        congress,
        opportunities,
        warm_queue,
        kb_nightly,
        kb_queue,
        kb_report,
        fa_live,
        fa_weekly,
        presjek,
        user_strategies,
        ops_check,
        backup,
        weekly_report,
        agent_desk,
        agent_eval,
    ]
    on_startup = startup
    cron_jobs = [
        cron(refresh_quotes, minute=set(range(0, 60, 5)), run_at_startup=True),
        cron(refresh_news, minute=set(range(2, 60, 10)), run_at_startup=True),
        cron(run_trading_engine, minute=set(range(1, 60, 5))),
        cron(run_scanner, minute={17}, run_at_startup=True),
        cron(dca_reminders, hour={8}, minute={5}),
        cron(news_desk, minute={27}, run_at_startup=True),
        cron(price_alerts, minute=set(range(3, 60, 5))),
        cron(congress, hour={6}, minute={41}, run_at_startup=True),
        cron(opportunities, hour={0, 14}, minute={37}, run_at_startup=True),
        cron(warm_queue, minute=set(range(60)), run_at_startup=True),  # open charts stay within ~1-2 min of live
        cron(trend_refresh, hour={23}, minute={37}, run_at_startup=True),
        cron(crypto_trend, hour={0}, minute={11}),
        cron(forward_test, hour={0}, minute={23}, run_at_startup=True),
        # round 36: paper tracking of strategy A on H4 (signals + push, never orders), hourly after the H1 close
        cron(trend_h4, minute={7}, run_at_startup=True),
        # round 81 (passed): Connors RSI(2) on NASDAQ-100 / S&P 500, FRED daily closes (signals + paper, never orders)
        cron(rsi2_index, hour={12, 20}, minute={43}, run_at_startup=True),
        # round 84 follow-up: US100 5-min ORB on paper, every 2 min in the NY cash session (signals only, no orders)
        cron(orb5_paper, weekday={0, 1, 2, 3, 4}, hour=set(range(13, 22)), minute=set(range(0, 60, 2))),
        # round 217: paper test of the portfolio without gold (IBS + TT on 6 indices, FX weekend gap), hourly after the
        # H1 close; weekend-gap levels are pushed from Friday's close (signals + paper, never orders)
        cron(paper217, minute={9}, run_at_startup=True),
        # ICT entry models (failed tests) live on M5 after each close; pushes only to users who switch them on
        cron(ict_live, minute=set(range(2, 60, 5))),
        # round 101 (passed, small n): DVOL stretch on BTC/ETH after the 00:00 UTC close (signals + paper, never orders)
        cron(dvol_stretch, hour={0, 6}, minute={17}, run_at_startup=True),
        # round 116 G1 (passed formally, fragile): Supertrend + EMA200 on 1h crypto after each hourly close (paper)
        cron(supertrend_1h, minute={2}, run_at_startup=True),
        # round 119 M1 (passed): weekly BTC/ETH momentum, decided at the Sunday close; daily run keeps the view fresh
        cron(tsmom_weekly, hour={0}, minute={7}, run_at_startup=True),
        # round 127 (passed, fragile): index volatility risk premium, after FRED publishes the previous close (paper)
        cron(index_vrp, hour={14}, minute={13}, run_at_startup=True),
        # rounds 138–144: paper signals of every night-hunt winner after each H1 close (never orders)
        cron(night_hunt, minute={11}, run_at_startup=True),
        cron(vol_forecast, minute={23}, run_at_startup=True),
        # round 38: one round of strategy ideas a day; winners tracked on paper after every H4 close (never orders)
        cron(strategy_hunt, hour={3}, minute={41}),
        cron(hunt_track, hour={0, 4, 8, 12, 16, 20}, minute={9}),
        # round 39 council: switched off (it ranked signals that themselves never passed a test); run on demand only
        # round 40: news bot, daily paper signals after the 00:00 UTC close (never orders)
        cron(news_bot, hour={0}, minute={29}),
        # Quarterly Theory bot: state, signals and a summary push at each daily quarter (never orders)
        cron(qt_bot, minute={1, 16, 31, 46}),
        # round 45 Donchian trend (crypto) and round 44 order flow model E: removed from the app at the user's request
        # (2026-12-11); code and history stay, the jobs no longer run.
        # round 59 (passed): funding carry, daily after 00:00 UTC (signals + paper, never orders)
        cron(funding_carry, hour={0}, minute={19}, run_at_startup=True),
        # knowledge lab: night run (new video metadata + all queued ideas), hourly queue, report 07:05 Zagreb (CET)
        cron(kb_nightly, hour={22}, minute={13}),
        cron(kb_queue, minute={49}),
        cron(kb_report, hour={6}, minute={5}),
        # fundamental analysis: measure each release ~1 h after it (every 15 min), weekly calendar + lab refresh
        cron(fa_live, minute={8, 23, 38, 53}, run_at_startup=True),
        cron(fa_weekly, weekday={6}, hour={21}, minute={47}),
        cron(presjek, weekday={0, 6}, hour={5, 20}, minute={43}, run_at_startup=True),
        # every user's own active strategies: signals (push) only to the owner, forward test; never orders
        cron(user_strategies, minute=set(range(2, 60, 5))),
        # operations: health check (push to admins when a job is late/failing), daily backup 02:19 UTC
        cron(ops_check, minute={4, 19, 34, 49}),
        cron(backup, hour={2}, minute={19}),
        # weekly report push, Sunday 17:53 UTC (~19 h Zagreb)
        cron(weekly_report, weekday={6}, hour={17}, minute={53}),
        # agentski stol (krug 28): daily verdicts on the desk elements, hourly paper outcomes
        cron(agent_desk, hour={21}, minute={43}),
        cron(agent_eval, minute={31}),
    ]
