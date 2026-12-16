"""Single entry point for every notification: dedup, the user's channel choice per group, quiet hours, hourly cap,
Web Push (VAPID; mobile and computer) and e-mail (SMTP)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import NotificationLog, PushSubscription, User
from app.services import vapid

Sender = Callable[[PushSubscription, dict], None]

# shared strategies whose signal pushes each user can switch on or off (Signali → Tehnika)
SIGNAL_SOURCES: dict[str, dict[str, str]] = {
    "TRADING": {
        "name": "SimpleICT strategy (zajednička, intraday)",
        "desc": "W/D/H4/H1 FVG → sweep + SMT + CISD → limit. FX i zlato, M5. Faze: zona, sweep, nalog spreman. "
        "Pala na testovima (krugovi 10–13, 29–32), pa je push po zadanom isključen; signali i dalje na ekranu.",
        "status": "NIJE PROŠLO TEST",
        "default": "off",
    },
    "CRYPTO_TREND": {
        "name": "Kripto dnevni trend",
        "desc": "Dnevni trend na kripto coinovima (svaki dan top 50 po prometu). Prošao backtest (krug 14, "
        "replikacija 19, krug 51 bez pristranosti preživljavanja); papirnato u tijeku.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    "TREND_H4": {
        "name": "Trend Following H4 (Donchian, krug 36)",
        "desc": "EMA 50/200 + Donchian 20 proboj na H4, SL i trailing 2×ATR. BTC, ETH (+ FX, zlato, US500, US100 "
        "uz OANDA ključ). Backtest blizu prolaza (p 0,0097); papirnato u tijeku.",
        "status": "live test",
    },
    "RSI2_INDEX": {
        "name": "RSI(2) povratak na indeksima (Connors, krug 81)",
        "desc": "Long US100 / US500 kad je zatvaranje iznad SMA200 i RSI(2) < 10, izlaz iznad SMA5. Prošao test "
        "nakon objave (Nasdaq 100 2009–2026: +0,43 % po tradeu, p 0,001); papirnato u tijeku.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    "ORB5": {
        "name": "ORB 5 min US100 (krug 84)",
        "desc": "Proboj raspona prvih 5 min od 09:30 NY, stop na drugoj strani, izlaz na zatvaranju 15:59. Backtest "
        "2022–2025 +0,25 R po tradeu (n 882), ali p 0,03 nije prošao prag; papirnato u tijeku.",
        "status": "live test",
    },
    "PORTFELJ217": {
        "name": "Portfelj IBS + TT + vikend gap (krug 217)",
        "desc": "Indeksi: IBS < 0,2 i Turnaround Tuesday (long sljedeće otvaranje → zatvaranje). Forex: zatvaranje "
        "vikend gapa ≥ 0,25 ATR (razine stižu prije otvaranja). Backtest 2007–2026 zajedno ≈ 13,7 %/god., pad −10,9 %; "
        "papirni test od 2026-12-12, ocjena nakon 6 mjeseci i 100 trejdova.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    **{
        cat: {
            "name": name,
            "desc": f"Uživo na M5 (EURUSD, GBPUSD, XAUUSD, US500, US100): {why}. Cilj 2 R. Model iz ICT zoološkog vrta "
            "(krugovi 66–70, ponovljeno 198–200) NIJE prošao test, zato je push po zadanom isključen.",
            "status": "NIJE PROŠLO TEST",
            "default": "off",
        }
        for cat, name, why in (
            ("ICT_FVG", "ICT FVG", "sweep → MSS → ulaz na rubu FVG-a"),
            ("ICT_FVG_CE", "ICT FVG 50 % (CE)", "sweep → MSS → ulaz na sredini FVG-a"),
            ("ICT_OTE", "ICT OTE", "sweep → MSS → ulaz u OTE zoni 62–79 %"),
            ("ICT_OB", "ICT order block", "sweep → MSS → ulaz na order blocku"),
            ("ICT_BREAKER", "ICT breaker", "ulaz na povratku na breaker"),
            ("ICT_UNICORN", "ICT unicorn", "ulaz u preklopu breakera i FVG-a"),
            ("ICT_IFVG", "ICT inverzni FVG", "ulaz na inverznom FVG-u"),
            ("ICT_TURTLE", "ICT turtle soup", "lažni proboj vrha/dna i povratak"),
            ("ICT_SB", "ICT silver bullet", "FVG u prozoru 03–04, 10–11, 14–15 NY"),
        )
    },
    "DVOL_STRETCH": {
        "name": "DVOL stretch BTC/ETH (krug 101)",
        "desc": "Long BTC/ETH kad je cijena iznad SMA200, a Deribit DVOL tri dana zaredom ≥ 5 % iznad SMA10; izlaz kad "
        "RSI(2) > 65. Backtest 2021–2026 +1,02 % po tradeu (n 74, p 0,023), mali uzorak; na DJIA, nafti i EURUSD isto "
        "pravilo ne radi (krug 102) → slab dokaz; papirnato u tijeku.",
        "status": "slab dokaz · papirnato u tijeku",
    },
    "SUPERTREND_1H": {
        "name": "Supertrend + EMA200 1h kripto (krug 116)",
        "desc": "Grokov bot: Supertrend(10, 3) okret uz EMA200 na satnim svijećama BTC/ETH/SOL/BNB, long i short. "
        "Backtest 2021–2026 +0,28 % po tradeu (n 2779, p 0,0105), ali samo +0,13 % s ulazom svijeću kasnije i gotovo "
        "sva dobit iz 2021 → slab i krhak dokaz; papirnato u tijeku.",
        "status": "slab dokaz · papirnato u tijeku",
    },
    "TSMOM_WEEKLY": {
        "name": "Tjedni momentum BTC/ETH (krug 119)",
        "desc": "Liu i Tsyvinski (2021): drži BTC/ETH idući tjedan samo ako je zadnjih 7 dana rastao, inače gotovina. "
        "Test samo poslije objave rada (2019–2026): +0,81 % neto tjedno, p 0,005, obje polovice > 0, 6/8 godina > 0, "
        "Sharpe 0,92 vs 0,88 kupi-i-drži; tek malo iznad nasumične izloženosti → papirnato u tijeku.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    "INDEX_VRP": {
        "name": "Premija volatilnosti indeksa (krug 127)",
        "desc": "Svakih 30 dana prodaja 30-dnevnog ATM straddlea na Nasdaq 100, S&P 500 i Dow Jones (VXN/VIX/VXD). "
        "Backtest +0,39 % nominala po ciklusu (n 550, p 0,005), ali krhko (uz 0,90 × indeks p 0,06) i s rizikom repa "
        "(najgori −27 %) → papirnato u tijeku.",
        "status": "krhak prolaz · papirnato u tijeku",
    },
    "NIGHT_HUNT": {
        "name": "Noćni lov (krugovi 138–144)",
        "desc": "Pravila koja su prošla noćni lov (tisuće nasumičnih pravila, sito trening → validacija → stabilnost → "
        "sreća → test uz BH korekciju): kripto trend/momentum (dnevno, 15 coinova) i zlato trend (PAXG, 4 h). Jedan "
        "zbirni push po klasi i svijeći → papirnato u tijeku.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    "COUNCIL": {
        "name": "Vijeće 7 agenata (krug 39)",
        "desc": "Za svaki novi signal: Atlas (makro), Lumen (vijesti ±15 min), Hydra (ocjena), Sentinel (rizik), "
        "Hephaestus (plan), Mnemosyne (dnevnik), Hermes (konačna odluka). Jedan push: UZMI ili PRESKOČI. Bez naloga. "
        "Ugašeno: odlučuje o signalima koji ni sami nisu prošli test.",
        "status": "UGAŠENO",
        "default": "off",
    },
    "QT": {
        "name": "Quarterly Theory bot",
        "desc": "Stanje po QT ciklusima (godina, mjesec, tjedan, dan, sesija) na početku svakog dnevnog kvartala, "
        "i signal kad London uzme stranu azijskog raspona i cijena se vrati preko true opena. Krug 20/21 i 41: nije "
        "prošao, pa je push po zadanom isključen. Ekran /qt ostaje kao karta tržišta.",
        "status": "NIJE PROŠLO TEST",
        "default": "off",
    },
    "NEWS": {
        "name": "Bot za vijesti (krug 40)",
        "desc": "Dnevni papirnati signali nakon US objava i iz tona vijesti, samo za pravila koja su prošla backtest.",
        "status": "live test",
    },
    "NEWS_ALL": {
        "name": "Bot za vijesti: sva pravila (i ona koja NISU prošla test)",
        "desc": "Isti bot, ali i signali pravila koja su pala na backtestu. Samo za praćenje; po zadanom isključeno.",
        "status": "NIJE PROŠLO TEST",
        "default": "off",
    },
    "news_desk": {
        "name": "Puls tržišta: preporuke iz vijesti i fundamenata",
        "desc": "Promjena preporuke po elementu iz vijesti i fundamenata. Pravila vijesti nisu prošla (krug 24), "
        "pa je push po zadanom isključen; Puls tržišta i dalje na ekranu.",
        "status": "NIJE PROŠLO TEST",
        "default": "off",
    },
    "CARRY": {
        "name": "Funding carry BTC/ETH (krug 59)",
        "desc": "Delta-neutralno: drži coin spot i short perpetual iste vrijednosti na Deribitu kad je funding zadnjih "
        "7 dana > 10 % godišnje, zatvori kad je zadnja 3 dana < 0. Backtest 2019–2026: ~6 % godišnje, prošao krug 59.",
        "status": "prošao backtest · papirnato u tijeku",
    },
    "HUNT": {
        "name": "Lov na strategije (krug 38)",
        "desc": "Ideje koje su prošle trening, validaciju i jedan pogled na test (uz Bonferroni). Papirnato praćenje "
        "od dana prolaza; push za nove signale i zatvorene trgovine.",
        "status": "live test",
    },
    "TREND": {
        "name": "Trend 12 mjeseci (ulaganja)",
        "desc": "Mjesečni trend po tržištima za dugoročna ulaganja; push kad se smjer promijeni.",
        "status": "live test",
    },
}


# ------------------------------------------------------------------ groups and channels (Obavijesti → Postavke)
GROUPS: dict[str, dict[str, str]] = {
    "signals": {"name": "Signali", "desc": "Signali strategija i tvojih strategija, cjenovni alarmi."},
    "invest": {"name": "Ulaganja", "desc": "Kupi / drži / prodaj za dionice koje pratiš ili imaš, nove prilike, DCA."},
    "news": {"name": "Važne vijesti", "desc": "Vijesti za elemente koje pratiš ili imaš, velike makro objave."},
    "system": {"name": "Sustav i izvještaji", "desc": "Tjedni izvještaj, jutarnji izvještaj laba, kvarovi sustava."},
}
CHANNELS = ("push", "email")
INVEST_CATS = {"TREND", "INVEST", "OPPORTUNITY", "DCA", "INVEST_VIEW", "news_desk", "portfolio"}
NEWS_CATS = {"NEWS", "BIG_NEWS", "CALENDAR", "MARKET", "CONGRESS", "FILING", "NEWS_STOCK"}
SYSTEM_CATS = {"SUSTAV", "LAB", "TJEDNI", "TEST"}


def group_of(category: str) -> str:
    if category in INVEST_CATS:
        return "invest"
    if category in NEWS_CATS:
        return "news"
    if category in SYSTEM_CATS:
        return "system"
    return "signals"


EMAIL_DEFAULT = {"signals": True, "invest": True, "news": True, "system": False}


def prefs_of(user: User) -> dict[str, dict[str, bool]]:
    """Channel switches per group. Default: push for everything; e-mail (to the address the account was registered
    with) for signals, investments and important news."""
    raw = user.notify_prefs or {}
    out = {}
    for g in GROUPS:
        cur = raw.get(g) if isinstance(raw.get(g), dict) else {}
        out[g] = {"push": bool(cur.get("push", True)), "email": bool(cur.get("email", EMAIL_DEFAULT[g]))}
    return out


def email_on(user: User) -> bool:
    """Main e-mail switch in Settings (on by default): off means no e-mail at all, whatever the groups say."""
    return bool((user.notify_prefs or {}).get("email_on", True))


def email_ready() -> bool:
    s = get_settings()
    return bool(s.smtp_host and (s.smtp_from or s.smtp_user))


def source_enabled(user: User, category: str) -> bool:
    if category not in SIGNAL_SOURCES:
        return True
    default = SIGNAL_SOURCES[category].get("default", "on") == "on"
    return bool((user.signal_sources or {}).get(category, default))


class SubscriptionGone(Exception):
    pass


def webpush_sender(sub: PushSubscription, payload: dict) -> None:
    from pywebpush import WebPushException, webpush

    s = get_settings()
    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=vapid.keys()[1],
            vapid_claims={"sub": s.vapid_subject},
            ttl=3600,
        )
    except WebPushException as exc:
        code = getattr(exc.response, "status_code", None)
        if code in (404, 410):
            raise SubscriptionGone() from exc
        raise


_sender: Sender = webpush_sender


def set_sender(sender: Sender) -> None:
    """Tests swap the transport."""
    global _sender
    _sender = sender


def in_quiet_hours(user: User, now: datetime) -> bool:
    local = now.astimezone(ZoneInfo(user.timezone)).hour
    start, end = user.quiet_start, user.quiet_end
    if start == end:
        return False
    return start <= local or local < end if start > end else start <= local < end


def sent_last_hour(db: Session, user: User, now: datetime) -> int:
    return (
        db.scalar(
            select(func.count(NotificationLog.id)).where(
                NotificationLog.user_id == user.id,
                NotificationLog.status == "sent",
                NotificationLog.created_at >= now - timedelta(hours=1),
            )
        )
        or 0
    )


Mailer = Callable[[str, str, str], None]


def smtp_mailer(to: str, subject: str, text: str) -> None:
    import smtplib
    from email.message import EmailMessage

    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


_mailer: Mailer = smtp_mailer


def set_mailer(mailer: Mailer) -> None:
    """Tests swap the e-mail transport."""
    global _mailer
    _mailer = mailer


def _email_text(title: str, body: str, url: str) -> str:
    base = get_settings().public_url.rstrip("/")
    link = f"\n\nOtvori: {base}{url}" if base else ""
    return (
        f"{title}\n\n{body}{link}\n\nInformativno, nije financijski savjet. Aplikacija ne izvršava naloge.\n"
        "Koje obavijesti stižu e-mailom biraš u SmartTrade → Obavijesti → Kamo stižu obavijesti."
    )


def _send_push(db: Session, user: User, title: str, body: str, url: str, tag: str) -> tuple[bool, str | None, bool]:
    """→ (delivered, reason when not, hard failure)."""
    if not vapid.ready():
        return False, "nema VAPID ključeva (vidi BLOCKERS.md)", False
    subs = list(db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)))
    if not subs:
        return False, "nema pretplaćenog uređaja", False
    payload = {"title": title, "body": f"{body}\nInformativno, nije financijski savjet.", "url": url, "tag": tag}
    delivered = 0
    for sub in subs:
        try:
            _sender(sub, payload)
            delivered += 1
        except SubscriptionGone:
            db.delete(sub)
        except Exception as exc:  # network error etc.
            print(f"[push] failed: {exc!r}")
    return (True, None, False) if delivered else (False, "slanje nije uspjelo", True)


def _send_email(user: User, title: str, body: str, url: str) -> tuple[bool, str | None, bool]:
    if not email_ready():
        return False, "e-mail nije postavljen na serveru (SMTP u .env)", False
    if not user.email:
        return False, "račun nema e-mail adresu", False
    try:
        _mailer(user.email, f"SmartTrade: {title}"[:200], _email_text(title, body, url))
    except Exception as exc:  # noqa: BLE001 - a mail server problem must not break the job
        print(f"[email] failed: {exc!r}")
        return False, "slanje e-maila nije uspjelo", True
    return True, None, False


def notify(
    db: Session,
    user: User,
    category: str,
    title: str,
    body: str,
    url: str = "/",
    dedup_key: str = "",
    now: datetime | None = None,
) -> str:
    now = now or datetime.now(UTC)
    dedup_key = dedup_key or f"{category}:{title}"
    seen = db.scalar(
        select(NotificationLog.id).where(NotificationLog.user_id == user.id, NotificationLog.dedup_key == dedup_key)
    )
    if seen is not None:
        return "duplicate"

    def log(status: str, reason: str | None = None) -> str:
        db.add(
            NotificationLog(
                user_id=user.id,
                dedup_key=dedup_key,
                category=category,
                title=title[:300],
                body=body[:1000],
                status=status,
                reason=reason,
                created_at=now,
            )
        )
        db.commit()
        return status

    if not source_enabled(user, category):
        return log("suppressed", "strategija isključena u Signali → Tehnika")
    prefs = prefs_of(user)
    if category == "TEST":  # the test goes to every channel the user uses anywhere
        want = {c: any(p[c] for p in prefs.values()) for c in CHANNELS}
    else:
        want = dict(prefs[group_of(category)])
    if not email_on(user):
        want["email"] = False
    elif want["email"] and want["push"] and not (email_ready() and user.email):
        want["email"] = False  # e-mail not set up yet: push alone, without a note in every log line
    if not any(want.values()):
        return log("suppressed", f"{GROUPS[group_of(category)]['name']}: isključeno u postavkama obavijesti")
    if sent_last_hour(db, user, now) >= user.push_max_per_hour:
        return log("suppressed", f"limit {user.push_max_per_hour}/h")
    got: list[str] = []
    reasons: list[str] = []
    hard = False
    if want["push"]:
        if in_quiet_hours(user, now):
            reasons.append("tihi sati")
        else:
            ok, why, bad = _send_push(db, user, title, body, url, dedup_key[:64])
            got += ["push"] if ok else []
            reasons += [why] if why else []
            hard |= bad
    if want["email"]:
        ok, why, bad = _send_email(user, title, body, url)
        got += ["e-mail"] if ok else []
        reasons += [why] if why else []
        hard |= bad
    if got:
        return log("sent", ", ".join(got) + (f" (nije: {'; '.join(reasons)})" if reasons else ""))
    return log("failed" if hard else "suppressed", "; ".join(reasons))
