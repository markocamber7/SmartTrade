import { TickMarkType, type Time, type UTCTimestamp } from "lightweight-charts";

/** Charts show candle times in the viewer's own time zone (as TradingView does when set to the local zone),
 *  not in UTC. Candles themselves are unchanged; only the labels are converted. */
const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
const f = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("hr-HR", { timeZone: tz, ...o });
const full = f({ day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" });
const hm = f({ hour: "2-digit", minute: "2-digit" });
const day = f({ day: "numeric", month: "short" });
const mon = f({ month: "short", year: "2-digit" });
const yr = f({ year: "numeric" });

const toDate = (t: Time) => new Date((typeof t === "number" ? (t as UTCTimestamp) : Date.UTC(0, 0, 1) / 1000) * 1000);

export const CHART_TZ = tz;

export const localTimeOptions = {
  localization: { timeFormatter: (t: Time) => full.format(toDate(t)) },
  timeScale: {
    tickMarkFormatter: (t: Time, type: TickMarkType) => {
      const d = toDate(t);
      if (type === TickMarkType.Year) return yr.format(d);
      if (type === TickMarkType.Month) return mon.format(d);
      if (type === TickMarkType.DayOfMonth) return day.format(d);
      return hm.format(d);
    },
  },
};

/** Big "DEMO" watermark so made-up test prices are never mistaken for the market. */
export function demoWatermark(isDemo: boolean) {
  return {
    visible: isDemo,
    text: "DEMO · izmišljene testne cijene",
    color: "rgba(233, 169, 74, 0.28)",
    fontSize: 22,
    horzAlign: "center" as const,
    vertAlign: "center" as const,
  };
}
