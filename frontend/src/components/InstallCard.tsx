import { useEffect, useState } from "react";
import { Card } from "./ui";

interface BIPEvent extends Event {
  prompt: () => Promise<void>;
}

export function InstallCard() {
  const [evt, setEvt] = useState<BIPEvent | null>(null);
  const standalone = typeof window !== "undefined" && window.matchMedia?.("(display-mode: standalone)").matches;
  const isIos = /iphone|ipad/i.test(navigator.userAgent);
  useEffect(() => {
    const h = (e: Event) => {
      e.preventDefault();
      setEvt(e as BIPEvent);
    };
    window.addEventListener("beforeinstallprompt", h);
    return () => window.removeEventListener("beforeinstallprompt", h);
  }, []);
  if (standalone) return null;
  return (
    <Card>
      <h3>Instaliraj aplikaciju</h3>
      {evt ? (
        <button className="btn primary" onClick={() => evt.prompt()}>Dodaj na početni zaslon</button>
      ) : isIos ? (
        <div className="small">Safari → ikona Dijeli → „Dodaj na početni zaslon”. Push obavijesti na iPhoneu rade samo tako instalirano.</div>
      ) : (
        <div className="small muted">U Chromeu: izbornik ⋮ → „Instaliraj aplikaciju”. Potreban je HTTPS (ili localhost).</div>
      )}
    </Card>
  );
}
