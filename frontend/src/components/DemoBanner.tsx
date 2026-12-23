import { Link } from "react-router-dom";
import { isGuest } from "../lib/api";

/** Gost vidi DEMO podatke; ova traka to jasno kaže i vodi na prijavu. */
export function DemoBanner() {
  if (!isGuest()) return null;
  return (
    <div className="demo-banner" role="status" data-testid="demo-banner">
      <span className="demo-tag">DEMO</span>
      <span className="demo-text">
        <b>Gledaš demo podatke.</b> Cijene su sintetičke, ne stvarne. Za live podatke, signale i obavijesti se prijavi.
      </span>
      <span className="demo-actions">
        <Link className="btn primary" to="/prijava">Prijava</Link>
        <Link className="btn" to="/prijava?novi=1">Besplatan račun</Link>
      </span>
    </div>
  );
}
