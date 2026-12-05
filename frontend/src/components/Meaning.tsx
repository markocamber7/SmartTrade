/** "Što znači": a plain-language line under a news item (built by the backend from the same rules as the tone score). */
export function Meaning({ text }: { text?: string | null }) {
  if (!text) return null;
  const up = text.includes("GORE"), down = text.includes("DOLJE");
  return (
    <div className="small" data-testid="news-meaning" style={{ marginTop: 3, lineHeight: 1.45, color: up ? "var(--green)" : down ? "var(--red)" : "var(--muted)" }}>
      <b>{up ? "▲" : down ? "▼" : "•"} Što znači:</b> {text} <span className="dim">(informativno, nije financijski savjet)</span>
    </div>
  );
}
