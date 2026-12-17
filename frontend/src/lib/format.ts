export function fmtPrice(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const abs = Math.abs(v);
  const digits = abs >= 1000 ? 2 : abs >= 10 ? 2 : abs >= 1 ? 4 : 5;
  return v.toLocaleString("hr-HR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtPct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const s = (v * 100).toLocaleString("hr-HR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${v > 0 ? "+" : ""}${s} %`;
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return v.toLocaleString("hr-HR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("hr-HR", {
    timeZone: "Europe/Zagreb",
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
