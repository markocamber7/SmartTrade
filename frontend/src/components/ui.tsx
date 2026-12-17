import type { ReactNode } from "react";
import { DISCLAIMER } from "../lib/api";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`card ${className}`}>{children}</div>;
}

export function DemoBadge({ show = true }: { show?: boolean }) {
  return show ? <span className="badge demo" title="Ovo nisu stvarni tržišni podaci">DEMO PODACI</span> : null;
}

export function LiveTestBadge({ show = true }: { show?: boolean }) {
  return show ? (
    <span className="badge" title="Prati se na novim podacima (forward test) prije potvrde">Live test</span>
  ) : null;
}

export function Disclaimer() {
  return <div className="disclaimer">{DISCLAIMER}</div>;
}

export function NoData({ text = "Nema podataka" }: { text?: string }) {
  return <div className="nodata">{text}</div>;
}

export function Loading() {
  return <div className="nodata">Učitavanje…</div>;
}

export function RiskBadge({ level }: { level: string | null | undefined }) {
  if (!level) return <span className="badge">Rizik: nema podataka</span>;
  const cls = level === "Nizak" ? "low" : level === "Srednji" ? "mid" : "high";
  return <span className={`badge ${cls}`}>{level}</span>;
}

export function TopBar({ title, sub, right }: { title: string; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="topbar-old">
      <div>
        <h1>{title}</h1>
        {sub ? <div className="sub">{sub}</div> : null}
      </div>
      {right}
    </div>
  );
}

export function Sparkline({ values, width = 80, height = 28 }: { values: number[]; width?: number; height?: number }) {
  if (!values || values.length < 2) return <svg width={width} height={height} style={{ maxWidth: "100%" }} aria-label="nema podataka" />;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pts = values
    .map((v, i) => `${((i / (values.length - 1)) * width).toFixed(1)},${(height - ((v - min) / span) * (height - 2) - 1).toFixed(1)}`)
    .join(" ");
  const color = values[values.length - 1] >= values[0] ? "var(--up)" : "var(--down)";
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ maxWidth: "100%", height: "auto" }} aria-hidden="true">
      <polyline fill="none" stroke={color} strokeWidth="1.6" points={pts} strokeLinejoin="round" />
    </svg>
  );
}
