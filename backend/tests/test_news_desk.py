from datetime import UTC, datetime, timedelta

import pytest

from app.models import NewsRecommendation
from app.services import news_desk as N
from app.services import sizing as S


def test_sentiment_stocks_and_currencies():
    assert N.sentiment("Apple beats estimates, record revenue", "", "stock", "AAPL") > 0
    assert N.sentiment("Regulator opens probe, shares plunge", "", "stock", "AAPL") < 0
    assert N.sentiment("Company holds annual meeting", "", "stock", "AAPL") == 0
    # hawkish ECB -> EUR up -> EURUSD positive; hawkish Fed -> USD up -> EURUSD negative
    assert N.sentiment("ECB signals rate hike as inflation rises", "", "fx", "EURUSD") == 1.0
    assert N.sentiment("Fed hawkish: higher for longer", "", "fx", "EURUSD") == -1.0
    assert N.sentiment("Fed signals rate cut", "", "metal", "XAUUSD") == 1.0


def test_news_score_needs_two_items_and_decays():
    assert N.news_score([(1.0, 1, 1.0)]) is None
    fresh = N.news_score([(1.0, 1, 1.0), (-1.0, 200, 1.0)])
    assert fresh is not None and fresh > 1.5  # the old negative item barely counts
    assert N.news_score([(1.0, 1, 1.0), (1.0, 2, 0.3)]) == pytest.approx(2.0)
    assert N.freshness(N.HALF_LIFE_H) == pytest.approx(0.5)


def test_combine_and_recommend_thresholds():
    w = {"macro": 0.3, "micro": 0.4, "news": 0.3}
    assert N.combine({"macro": None, "micro": None, "news": None}, w) is None
    assert N.combine({"macro": 2.0, "micro": None, "news": 0.0}, w) == pytest.approx(1.0)
    assert N.recommend(None) == "NEMA"
    assert N.recommend(0.75) == "KUPI"
    assert N.recommend(-0.8) == "PRODAJ"
    assert N.recommend(0.2) == "DRZI"


def test_confidence_levels():
    assert N.confidence({"macro": 1.0, "micro": 1.2, "news": 0.8}, 6) == "visoka"
    assert N.confidence({"macro": 1.0, "micro": -1.2, "news": None}, 6) == "srednja"
    assert N.confidence({"macro": None, "micro": None, "news": 1.0}, 2) == "niska"


def test_push_only_on_threshold_cross_or_big_change():
    prev = NewsRecommendation(symbol="X", rec="DRZI", score=0.2, confidence="niska", components={})
    assert N.should_push(None, "KUPI", 1.0)
    assert not N.should_push(None, "DRZI", 0.1)
    assert N.should_push(prev, "KUPI", 0.9)
    assert not N.should_push(prev, "DRZI", 0.5)
    assert N.should_push(prev, "DRZI", -0.7) is False  # change 0.9 < 1
    assert N.should_push(prev, "NEMA", None) is False


def test_macro_mapping():
    m = {
        "series": {
            "DGS2": {"last": 4.0, "chg20": 0.25, "date": "x"},
            "DFII10": {"last": 2.0, "chg20": 0.25, "date": "x"},
        }
    }
    assert N.macro_score("fx", "EURUSD", m)[0] == pytest.approx(-1.0)
    assert N.macro_score("fx", "USDJPY", m)[0] == pytest.approx(1.0)
    assert N.macro_score("metal", "XAUUSD", m)[0] == pytest.approx(-1.0)
    assert N.macro_score("stock", "AAPL", m)[0] == pytest.approx(-0.5)
    assert N.macro_score("fx", "EURUSD", {"series": {}})[0] is None


def test_close_on_or_after_has_no_lookahead():
    from app.services.providers.base import CandleDTO

    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    cs = [CandleDTO(t0 + timedelta(days=i), 1, 1, 1, 100 + i, 0) for i in range(5)]
    assert N._close_on_or_after(cs, t0 + timedelta(days=2, hours=1)) == 103
    assert N._close_on_or_after(cs, t0 + timedelta(days=9)) is None


def test_investment_allocation_rules():
    a = S.investment_allocation(10_000, "stock")
    assert a["max_amount"] == 1000.0
    assert S.investment_allocation(10_000, "crypto")["max_fraction"] == 0.05
    assert S.investment_allocation(10_000, "etf")["etf_core_min"] == 0.5


@pytest.mark.parametrize(
    "title,summary,cls,sym,sign,words",
    [
        ("US CPI rises more than expected", "", "fx", "EURUSD", -1, "Inflacija za USD viša"),
        ("UK unemployment rises to 5%", "", "fx", "GBPAUD", -1, "slabija funta"),
        ("Australian retail sales fall unexpectedly", "", "fx", "AUDNZD", -1, "maloprodaja"),
        ("Japan warns of intervention as yen slides", "", "fx", "USDJPY", -1, "intervencija"),
        ("Missile attack in Red Sea raises tensions", "", "fx", "AUDJPY", -1, "sigurno"),
        ("Missile attack in Red Sea raises tensions", "", "metal", "XAUUSD", 1, "zlato češće ide GORE"),
        ("Brent crude jumps 4% on OPEC cuts", "", "fx", "USDCAD", -1, "Nafta raste"),
        ("Gold hits record as dollar weakens", "", "metal", "XAUUSD", 1, "dolar slabi"),
        ("Fed hawkish: higher for longer", "", "index", "US500", -1, "skuplji novac"),
        ("USD: CPI m/m", "forecast: 0.3%, previous: 0.2%", "fx", "EURUSD", 0, "prognoza 0.3%"),
        ("GBP: Official Bank Rate", "", "fx", "EURUSD", 0, "nije valuta iz EURUSD"),
        ("Tesla CEO tweets", "", "fx", "EURUSD", 0, "vjerojatno mali"),
        ("Toil and warnings in the oil-free warehouse", "", "fx", "AUDJPY", 0, "vjerojatno mali"),
    ],
)
def test_news_meaning_for_the_pair(title, summary, cls, sym, sign, words):
    score, text = N.read_news(title, summary, cls, sym)
    assert (score > 0) - (score < 0) == sign
    assert words in text
    if sign == 0:  # a calendar preview or unrelated news never claims a direction
        assert "GORE" not in text and "DOLJE" not in text
    assert N.sentiment(title, summary, cls, sym) == score and N.explain(title, summary, cls, sym) == text
