import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { GLOSSARY } from "../lib/glossary";

/** A hard word with a plain-language explanation on click / tap. Unknown keys render the text unchanged. */
export function Term({ k, children }: { k: string; children?: ReactNode }) {
  const g = GLOSSARY[k];
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  const id = useId();
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  if (!g) return <>{children}</>;
  return (
    <span className="term" ref={ref}>
      <button type="button" className="term-btn" aria-expanded={open} aria-describedby={open ? id : undefined}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((o) => !o); }}>
        {children ?? g.term}
      </button>
      {open ? (
        <span role="tooltip" id={id} className="term-pop" data-testid={`term-${k}`}>
          <b>{g.term}</b>
          <span>{g.short}</span>
          <Link to={`/rjecnik#${k}`} onClick={() => setOpen(false)}>Više u rječniku →</Link>
        </span>
      ) : null}
    </span>
  );
}

/** "Kako čitati ovaj ekran": short beginner notes at the top of a screen; can be closed and is remembered. */
export function HowToRead({ id, children }: { id: string; children: ReactNode }) {
  const key = `st_howto_${id}`;
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(key) !== "zatvoreno";
    } catch {
      return true;
    }
  });
  const set = (v: boolean) => {
    setOpen(v);
    try {
      localStorage.setItem(key, v ? "otvoreno" : "zatvoreno");
    } catch {
      /* private mode */
    }
  };
  return (
    <div className={`howto ${open ? "open" : ""}`} data-testid={`howto-${id}`}>
      <button type="button" className="howto-h" aria-expanded={open} onClick={() => set(!open)}>
        <span>Kako čitati ovaj ekran</span>
        <span aria-hidden="true">{open ? "–" : "+"}</span>
      </button>
      {open ? <div className="howto-b">{children}</div> : null}
    </div>
  );
}
