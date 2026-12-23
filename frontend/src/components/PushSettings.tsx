import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, post } from "../lib/api";
import { Card } from "./ui";

function urlB64ToUint8Array(base64: string): Uint8Array {
  const padding = "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob((base64 + padding).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

interface Me {
  quiet_start: number;
  quiet_end: number;
  push_max_per_hour: number;
}

export function PushSettings() {
  const [msg, setMsg] = useState<string>("");
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/api/me") });
  const [form, setForm] = useState<Me | null>(null);
  const f = form ?? me.data ?? null;
  const isIos = /iphone|ipad/i.test(navigator.userAgent);
  const standalone = window.matchMedia?.("(display-mode: standalone)").matches;

  async function enable() {
    try {
      const { key } = await api<{ key: string | null }>("/api/push/vapid-public-key");
      if (!key) return setMsg("Server nema VAPID ključeve (vidi docs/BLOCKERS.md).");
      if (!("serviceWorker" in navigator) || !("PushManager" in window))
        return setMsg(isIos && !standalone ? "Na iPhoneu prvo dodaj aplikaciju na početni zaslon." : "Preglednik ne podržava push.");
      const perm = await Notification.requestPermission();
      if (perm !== "granted") return setMsg("Dozvola za obavijesti nije dana.");
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlB64ToUint8Array(key) });
      await post("/api/push/subscribe", sub.toJSON());
      setMsg("Push obavijesti su uključene na ovom uređaju.");
    } catch (e) {
      setMsg(`Greška: ${(e as Error).message}`);
    }
  }

  async function test() {
    const r = await post<{ status: string }>("/api/push/test");
    setMsg(r.status === "sent" ? "Test poslan." : `Nije poslano (${r.status}) — vidi dnevnik obavijesti.`);
  }

  async function save() {
    if (!f) return;
    await api("/api/settings/notifications", { method: "PUT", body: JSON.stringify(f) });
    setMsg("Spremljeno.");
    me.refetch();
  }

  return (
    <Card>
      <h3>Push obavijesti</h3>
      {isIos && !standalone ? (
        <div className="banner info">iPhone: Safari → Dijeli → „Dodaj na početni zaslon”, pa otvori aplikaciju s početnog zaslona.</div>
      ) : null}
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <button className="btn primary" onClick={enable}>
          Uključi na ovom uređaju
        </button>
        <button className="btn" onClick={test}>
          Pošalji test
        </button>
      </div>
      {f ? (
        <div className="row" style={{ gap: 8, marginTop: 6 }}>
          <div className="grow">
            <label htmlFor="qs">Tihi sati od</label>
            <input id="qs" type="number" min={0} max={23} value={f.quiet_start}
              onChange={(e) => setForm({ ...f, quiet_start: Number(e.target.value) })} />
          </div>
          <div className="grow">
            <label htmlFor="qe">do</label>
            <input id="qe" type="number" min={0} max={23} value={f.quiet_end}
              onChange={(e) => setForm({ ...f, quiet_end: Number(e.target.value) })} />
          </div>
          <div className="grow">
            <label htmlFor="mx">Najviše/sat</label>
            <input id="mx" type="number" min={0} max={30} value={f.push_max_per_hour}
              onChange={(e) => setForm({ ...f, push_max_per_hour: Number(e.target.value) })} />
          </div>
        </div>
      ) : null}
      <div style={{ marginTop: 10 }}>
        <button className="btn" onClick={save}>
          Spremi postavke
        </button>
      </div>
      {msg ? <div className="small" style={{ marginTop: 8 }}>{msg}</div> : null}
    </Card>
  );
}
