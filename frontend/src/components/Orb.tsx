import { useEffect, useRef } from "react";

export interface OrbItem {
  label: string;
  value: string;
  sub?: string;
  spark?: number[];
  status?: string;
  active: boolean; // particles flow only when the item had real events today
}

const W = 960;
const H = 390;
const CX = 480;
const CY = 200;
const R = 140;
const BW = 236; // box width
const BH = 58; // box height
const LX = 8; // left boxes x
const RX = W - 8 - BW; // right boxes x

function sparkPath(v: number[] | undefined, x0: number, y0: number, w: number, h: number): string | null {
  if (!v || v.length < 2 || Math.max(...v) === Math.min(...v)) return null;
  const min = Math.min(...v);
  const span = Math.max(...v) - min || 1;
  return v.map((x, i) => `${i ? "L" : "M"}${(x0 + (i / (v.length - 1)) * w).toFixed(1)} ${(y0 - ((x - min) / span) * h).toFixed(1)}`).join(" ");
}

/** Dot sphere with source lines in and output lines out (docs/design/D1). Respects prefers-reduced-motion. */
export function Orb({ left, right, label }: { left: OrbItem[]; right: OrbItem[]; label: string }) {
  const g = useRef<SVGGElement>(null);
  useEffect(() => {
    const el = g.current;
    if (!el) return;
    const N = 900;
    const P: number[][] = [];
    const ga = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) {
      const y = 1 - (2 * (i + 0.5)) / N;
      const r = Math.sqrt(1 - y * y);
      const t = ga * i;
      P.push([Math.cos(t) * r, y, Math.sin(t) * r]);
    }
    const ns = "http://www.w3.org/2000/svg";
    el.replaceChildren();
    const C = P.map((_, i) => {
      const c = document.createElementNS(ns, "circle");
      c.setAttribute("fill", i % 9 === 0 ? "#E9A94A" : "#BFEFD3");
      el.appendChild(c);
      return c;
    });
    const draw = (a: number) => {
      const ca = Math.cos(a);
      const sa = Math.sin(a);
      for (let i = 0; i < N; i++) {
        const p = P[i];
        const x = p[0] * ca + p[2] * sa;
        const z = -p[0] * sa + p[2] * ca;
        const d = (z + 1) / 2;
        C[i].setAttribute("cx", (CX + x * R).toFixed(1));
        C[i].setAttribute("cy", (CY + p[1] * R).toFixed(1));
        C[i].setAttribute("r", (0.7 + d * 1.6).toFixed(2));
        C[i].setAttribute("fill-opacity", (0.15 + d * 0.85).toFixed(2));
      }
    };
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    let a = 0.6;
    draw(a);
    if (reduce) return;
    let raf = 0;
    const loop = () => {
      a += 0.004;
      draw(a);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  const span = H - 34 - BH - 8;
  const ly = (i: number, n: number) => 34 + (n <= 1 ? span / 2 : (i * span) / (n - 1));
  const lpath = (i: number, n: number) => {
    const y = ly(i, n) + BH / 2;
    const ty = CY - 30 + (n <= 1 ? 30 : (i * 60) / (n - 1));
    const x0 = LX + BW;
    const x1 = CX - R + 6;
    return `M${x0} ${y} C ${x0 + 60} ${y}, ${x1 - 50} ${ty}, ${x1} ${ty}`;
  };
  const rpath = (i: number, n: number) => {
    const y = ly(i, n) + BH / 2;
    const sy = CY - 30 + (n <= 1 ? 30 : (i * 60) / (n - 1));
    const x0 = CX + R - 6;
    return `M${x0} ${sy} C ${x0 + 50} ${sy}, ${RX - 60} ${y}, ${RX} ${y}`;
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={label} style={{ display: "block" }}>
      <style>{`
        @keyframes flow{0%{offset-distance:0%;opacity:0}12%{opacity:1}88%{opacity:1}100%{offset-distance:100%;opacity:0}}
        @keyframes ring{0%{transform:scale(1);opacity:.6}100%{transform:scale(12);opacity:0}}
        .orb-p{offset-rotate:0deg;animation:flow 3.4s linear infinite}
        .orb-ring{transform-origin:${CX}px ${CY}px;animation:ring 2.6s ease-out infinite}
        @media (prefers-reduced-motion:reduce){.orb-p,.orb-ring{animation:none}.orb-p{opacity:0}}
      `}</style>
      <g fill="none" stroke="#2C3A4E" strokeWidth="1.4">
        {left.map((_, i) => <path key={`l${i}`} d={lpath(i, left.length)} />)}
        {right.map((_, i) => <path key={`r${i}`} d={rpath(i, right.length)} />)}
      </g>
      <g ref={g} />
      <circle className="orb-ring" cx={CX} cy={CY} r="11" fill="none" stroke="#6EE7A0" strokeWidth="1.4" />
      <circle cx={CX} cy={CY} r="7" fill="#6EE7A0" />
      <g fill="#9FE8BF">
        {left.flatMap((it, i) =>
          it.active ? [0, 1].map((k) => (
            <circle key={`pl${i}${k}`} className="orb-p" r="3.4" style={{ offsetPath: `path('${lpath(i, left.length)}')`, animationDelay: `${-(i * 0.7 + k * 1.7)}s` } as React.CSSProperties} />
          )) : [],
        )}
      </g>
      <g fill="#E9A94A">
        {right.flatMap((it, i) =>
          it.active ? [0, 1].map((k) => (
            <circle key={`pr${i}${k}`} className="orb-p" r="3.4" style={{ offsetPath: `path('${rpath(i, right.length)}')`, animationDelay: `${-(i * 0.5 + k * 1.6)}s` } as React.CSSProperties} />
          )) : [],
        )}
      </g>
      <g fontFamily="JetBrains Mono, monospace">
        <text x={LX} y="20" fontSize="12" letterSpacing="1.8" fill="#7A8696">IZVORI DANAS</text>
        <text x={RX + BW} y="20" fontSize="12" letterSpacing="1.8" fill="#7A8696" textAnchor="end">IZLAZ DANAS</text>
        {left.map((it, i) => {
          const y = ly(i, left.length);
          const sp = sparkPath(it.spark, LX + 14, y + BH - 9, BW - 40, 11);
          const st = it.status === "radi" ? "#6EE7A0" : it.status === "greška" ? "#FB7185" : "#566070";
          return (
            <g key={it.label}>
              <rect x={LX} y={y} width={BW} height={BH} rx="4" fill="#10141A" stroke="#26303C" />
              <rect x={LX} y={y} width="3" height={BH} fill="#4F8FD6" />
              <text x={LX + 14} y={y + 22} fontSize="13" letterSpacing="1" fill="#B4BDC9">{it.label}</text>
              <text x={LX + BW - 12} y={y + 26} fontSize="24" fill="#E6EAF0" textAnchor="end">{it.value}</text>
              {sp ? <path d={sp} fill="none" stroke="#4F8FD6" strokeWidth="1.6" /> : (
                <text x={LX + 14} y={y + 46} fontSize="12" fill={st}>● {it.status}</text>
              )}
            </g>
          );
        })}
        {right.map((it, i) => {
          const y = ly(i, right.length);
          const sp = sparkPath(it.spark, RX + 14, y + BH - 9, BW - 70, 11);
          return (
            <g key={it.label}>
              <rect x={RX} y={y} width={BW} height={BH} rx="4" fill="#10141A" stroke="#26303C" />
              <rect x={RX + BW - 3} y={y} width="3" height={BH} fill={i === right.length - 1 ? "#6EE7A0" : "#E9A94A"} />
              <text x={RX + 14} y={y + 22} fontSize="13" letterSpacing="1" fill="#B4BDC9">{it.label}</text>
              <text x={RX + BW - 14} y={y + 26} fontSize="24" fill="#E6EAF0" textAnchor="end">{it.value}</text>
              {sp ? <path d={sp} fill="none" stroke="#E9A94A" strokeWidth="1.6" /> : <text x={RX + 14} y={y + 46} fontSize="12" fill="#7A8696">{it.sub}</text>}
            </g>
          );
        })}
      </g>
    </svg>
  );
}
