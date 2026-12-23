import { useEffect, useRef } from "react";

export interface OrbItem {
  label: string;
  value: string;
  sub?: string;
  spark?: number[];
  status?: string;
  active: boolean; // particles flow only when the item had real events today
}

const W = 1120;
const H = 330;
const CX = 560;
const CY = 165;
const R = 100;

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
        C[i].setAttribute("r", (0.5 + d * 1.1).toFixed(2));
        C[i].setAttribute("fill-opacity", (0.1 + d * 0.8).toFixed(2));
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

  const ly = (i: number, n: number) => 36 + (n <= 1 ? 105 : (i * 210) / (n - 1));
  const lpath = (i: number, n: number) => {
    const y = ly(i, n) + 24;
    const ty = CY - 18 + (n <= 1 ? 18 : (i * 36) / (n - 1));
    return `M262 ${y} C 380 ${y}, 420 ${ty}, ${CX - R + 4} ${ty}`;
  };
  const rpath = (i: number, n: number) => {
    const y = ly(i, n) + 24;
    const sy = CY - 15 + (n <= 1 ? 15 : (i * 30) / (n - 1));
    return `M${CX + R - 4} ${sy} C 700 ${sy}, 760 ${y}, 858 ${y}`;
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={label} style={{ display: "block" }}>
      <style>{`
        @keyframes flow{0%{offset-distance:0%;opacity:0}12%{opacity:1}88%{opacity:1}100%{offset-distance:100%;opacity:0}}
        @keyframes ring{0%{transform:scale(1);opacity:.5}100%{transform:scale(9);opacity:0}}
        .orb-p{offset-rotate:0deg;animation:flow 3.4s linear infinite}
        .orb-ring{transform-origin:${CX}px ${CY}px;animation:ring 2.6s ease-out infinite}
        @media (prefers-reduced-motion:reduce){.orb-p,.orb-ring{animation:none}.orb-p{opacity:0}}
      `}</style>
      <g fill="none" stroke="#243040" strokeWidth="1">
        {left.map((_, i) => <path key={`l${i}`} d={lpath(i, left.length)} />)}
        {right.map((_, i) => <path key={`r${i}`} d={rpath(i, right.length)} />)}
      </g>
      <g ref={g} />
      <circle className="orb-ring" cx={CX} cy={CY} r="10" fill="none" stroke="#6EE7A0" strokeWidth="1" />
      <circle cx={CX} cy={CY} r="5" fill="#6EE7A0" />
      <g fill="#9FE8BF">
        {left.flatMap((it, i) =>
          it.active ? [0, 1].map((k) => (
            <circle key={`pl${i}${k}`} className="orb-p" r="2.4" style={{ offsetPath: `path('${lpath(i, left.length)}')`, animationDelay: `${-(i * 0.7 + k * 1.7)}s` } as React.CSSProperties} />
          )) : [],
        )}
      </g>
      <g fill="#E9A94A">
        {right.flatMap((it, i) =>
          it.active ? [0, 1].map((k) => (
            <circle key={`pr${i}${k}`} className="orb-p" r="2.4" style={{ offsetPath: `path('${rpath(i, right.length)}')`, animationDelay: `${-(i * 0.5 + k * 1.6)}s` } as React.CSSProperties} />
          )) : [],
        )}
      </g>
      <g fontFamily="JetBrains Mono, monospace">
        <text x="42" y="20" fontSize="9" letterSpacing="1.6" fill="#566070">IZVORI DANAS</text>
        <text x="1078" y="20" fontSize="9" letterSpacing="1.6" fill="#566070" textAnchor="end">IZLAZ DANAS</text>
        {left.map((it, i) => {
          const y = ly(i, left.length);
          const sp = sparkPath(it.spark, 56, y + 40, 180, 10);
          const st = it.status === "radi" ? "#6EE7A0" : it.status === "greška" ? "#FB7185" : "#566070";
          return (
            <g key={it.label}>
              <rect x="42" y={y} width="220" height="48" rx="4" fill="#10141A" stroke="#1E2630" />
              <rect x="42" y={y} width="2" height="48" fill="#4F8FD6" />
              <text x="56" y={y + 20} fontSize="10" letterSpacing="1.2" fill="#9AA4B2">{it.label}</text>
              <text x="248" y={y + 22} fontSize="20" fill="#E6EAF0" textAnchor="end">{it.value}</text>
              {sp ? <path d={sp} fill="none" stroke="#4F8FD6" strokeWidth="1.2" /> : (
                <text x="56" y={y + 38} fontSize="9" fill={st}>● {it.status}</text>
              )}
            </g>
          );
        })}
        {right.map((it, i) => {
          const y = ly(i, right.length);
          const sp = sparkPath(it.spark, 872, y + 40, 150, 10);
          return (
            <g key={it.label}>
              <rect x="858" y={y} width="220" height="48" rx="4" fill="#10141A" stroke="#1E2630" />
              <rect x="1076" y={y} width="2" height="48" fill={i === right.length - 1 ? "#6EE7A0" : "#E9A94A"} />
              <text x="872" y={y + 20} fontSize="10" letterSpacing="1.2" fill="#9AA4B2">{it.label}</text>
              <text x="1060" y={y + 22} fontSize="20" fill="#E6EAF0" textAnchor="end">{it.value}</text>
              {sp ? <path d={sp} fill="none" stroke="#E9A94A" strokeWidth="1.2" /> : <text x="872" y={y + 38} fontSize="9" fill="#566070">{it.sub}</text>}
            </g>
          );
        })}
      </g>
    </svg>
  );
}
