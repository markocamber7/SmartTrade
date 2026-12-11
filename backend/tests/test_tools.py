import io
import zipfile
from datetime import UTC, datetime

import httpx
import pytest

from app.services import congress as C
from app.services import sec_facts as S
from app.services import tools as T
from app.services.providers.base import ProviderUnavailable
from app.services.providers.openbb_provider import OpenBBProvider

FACTS = {
    "facts": {
        "us-gaap": {
            "Revenues": {
                "units": {
                    "USD": [
                        {"frame": "CY2024Q3", "val": 100.0, "end": "2024-09-30"},
                        {"frame": "CY2025Q2", "val": 110.0, "end": "2025-06-30"},
                        {"frame": "CY2025Q3", "val": 120.0, "end": "2025-09-30", "filed": "2025-10-30", "form": "10-Q"},
                        {"frame": "CY2025", "val": 999.0, "end": "2025-12-31"},
                    ]
                }
            },
            "NetIncomeLoss": {"units": {"USD": [{"frame": "CY2025Q3", "val": 24.0}]}},
            "EarningsPerShareDiluted": {
                "units": {"USD/shares": [{"frame": "CY2024Q3", "val": 1.0}, {"frame": "CY2025Q3", "val": 1.5}]}
            },
            "LongTermDebt": {"units": {"USD": [{"frame": "CY2025Q3I", "val": 300.0, "end": "2025-09-30"}]}},
            "StockholdersEquity": {"units": {"USD": [{"frame": "CY2025Q3I", "val": 100.0, "end": "2025-09-30"}]}},
        }
    }
}


def test_sec_summary_uses_latest_quarter_and_yoy():
    s = S.summarize_facts(FACTS)
    assert s["quarter"] == "CY2025Q3"
    assert s["revenue_yoy"] == pytest.approx(0.20)
    assert s["net_margin"] == pytest.approx(0.20)
    assert s["eps_yoy"] == pytest.approx(0.5)
    assert s["debt_to_equity"] == pytest.approx(3.0)
    sc, why = S.score(s)
    assert sc == 1.0  # +1 growth, +1 margin, -1 leverage
    assert any("prihod" in w for w in why)


def test_sec_without_revenue_is_no_data():
    assert S.summarize_facts({"facts": {}})["status"] == "no_data"
    assert S.score({"status": "no_data"}) == (None, [])


XML = b"""<FinancialDisclosure>
<Member><Prefix>Hon.</Prefix><Last>Pelosi</Last><First>Nancy</First><FilingType>P</FilingType><StateDst>CA11</StateDst>
<Year>2026</Year><FilingDate>11/20/2026</FilingDate><DocID>20031234</DocID></Member>
<Member><Last>Smith</Last><First>John</First><FilingType>O</FilingType><StateDst>TX01</StateDst><FilingDate>11/21/2026</FilingDate><DocID>1</DocID></Member>
<Member><Last>Old</Last><First>Ann</First><FilingType>P</FilingType><StateDst>NY02</StateDst><FilingDate>01/02/2026</FilingDate><DocID>2</DocID></Member>
</FinancialDisclosure>"""


def test_congress_index_keeps_recent_ptr_only():
    out = C.parse_index(XML, 2026, datetime(2026, 10, 1, tzinfo=UTC))
    assert len(out) == 1
    f = out[0]
    assert f["name"] == "Nancy Pelosi" and f["district"] == "CA11"
    assert f["url"].endswith("/2026/20031234.pdf")
    n = C.to_news(f)
    assert n.kind == "CONGRESS" and n.source == "House Clerk" and "PTR 20031234" in n.title


def test_congress_fetch_reads_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("2026FD.xml", XML)

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=buf.getvalue())

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = C.fetch_filings(days=36500, client=client)
    assert any(f["doc"] == "20031234" for f in out)


def test_congress_fetch_error_is_reported():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    with pytest.raises(ProviderUnavailable):
        C.fetch_filings(client=client)


def test_alert_crossing():
    assert T.crossed("above", 100, 100.0) and T.crossed("above", 100, 101)
    assert not T.crossed("above", 100, 99.9)
    assert T.crossed("below", 100, 99) and not T.crossed("below", 100, 100.1)


def test_checklist_requires_all_answers_and_checks():
    good = {k: "dovoljno dugačak odgovor" for k, _ in T.QUESTIONS}
    analysis = {
        "risk": {"position": {"rr": 2.5}, "guard": {"allowed": True, "reason": "u redu"}, "setup": {"dir": 1}},
        "htf_dir": 1,
        "against_fundamentals": False,
        "event": None,
    }
    assert T.evaluate_checklist(good, analysis)["ready"]
    short = {**good, "stop": "kratko"}
    assert not T.evaluate_checklist(short, analysis)["ready"]
    low_rr = {**analysis, "risk": {**analysis["risk"], "position": {"rr": 1.2}}}
    r = T.evaluate_checklist(good, low_rr)
    assert not r["ready"] and not r["checks"]["rr"]["ok"]
    against = {**analysis, "htf_dir": -1}
    assert not T.evaluate_checklist(good, against)["checks"]["htf"]["ok"]


class _Res:
    def __init__(self, rows):
        self.rows = rows

    def to_df(self):
        import pandas as pd

        return pd.DataFrame(self.rows).set_index("date")


class _Obb:
    class equity:  # noqa: N801
        class price:  # noqa: N801
            calls: list = []

            @staticmethod
            def historical(symbol, start_date, interval, provider):
                _Obb.equity.price.calls.append((symbol, interval, provider))
                return _Res(
                    [
                        {
                            "date": datetime(2026, 1, 5, h, tzinfo=UTC),
                            "open": 1.0,
                            "high": 2.0 + h,
                            "low": 0.5,
                            "close": 1.5,
                            "volume": 10,
                        }
                        for h in range(8)
                    ]
                )


def test_openbb_adapter_maps_rows_and_aggregates_4h():
    p = OpenBBProvider("fmp", obb=_Obb)
    assert p.supports("AAPL", "stock") and not p.supports("BTCUSDT", "crypto")
    c1 = p.get_candles("AAPL", "1h", 10)
    assert len(c1) == 8 and c1[0].close == 1.5
    c4 = p.get_candles("AAPL", "4h", 10)
    assert len(c4) == 2 and c4[0].high == 5.0 and c4[0].volume == 40
    assert _Obb.equity.price.calls[-1] == ("AAPL", "1h", "fmp")


def test_openbb_missing_package_is_reported():
    p = OpenBBProvider("fmp")
    with pytest.raises(ProviderUnavailable):
        p.get_candles("AAPL", "1d", 5)
