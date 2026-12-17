import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, del, isGuest, post } from "../lib/api";
import { SymbolSearch } from "./SymbolSearch";
import { Card } from "./ui";

type Channel = "push" | "email";
interface Prefs {
  groups: { key: string; name: string; desc: string }[];
  prefs: Record<string, Record<Channel, boolean>>;
  email_on: boolean;
  channels: {
    push: { ready: boolean; devices: number; note: string };
    email: { ready: boolean; address: string | null; note: string | null };
  };
}

const CH: { key: Channel; label: string }[] = [
  { key: "push", label: "Mobitel i računalo" },
  { key: "email", label: "E-mail" },
];

/** Kamo stižu obavijesti: za svaku vrstu (signali, ulaganja, vijesti, sustav) biraš push i/ili e-mail. */
export function NotifyChannels() {
  if (isGuest()) {
    return (
      <Card>
        <h3>Kamo stižu obavijesti</h3>
        <p className="small muted">
          Obavijesti za signale, ulaganja (kupi / prodaj) i važne vijesti stižu na mobitel, računalo ili e-mail.{" "}
          <Link to="/prijava">Prijavi se</Link> za live podatke i obavijesti.
        </p>
      </Card>
    );
  }
  return <ChannelsCard />;
}

function ChannelsCard() {
  const qc = useQueryClient();
  const { data, isError } = useQuery({ queryKey: ["notify-prefs"], queryFn: () => api<Prefs>("/api/settings/notify-prefs") });
  const save = useMutation({
    mutationFn: (body: { prefs?: Prefs["prefs"]; email_on?: boolean }) =>
      api<Prefs>("/api/settings/notify-prefs", { method: "PUT", body: JSON.stringify(body) }),
    onSuccess: (d) => qc.setQueryData(["notify-prefs"], d),
  });
  const [msg, setMsg] = useState<string | null>(null);
  if (isError) return null;
  if (!data) return <Card><p className="small muted">Učitavam postavke obavijesti…</p></Card>;

  const toggle = (g: string, c: Channel) =>
    save.mutate({ prefs: { ...data.prefs, [g]: { ...data.prefs[g], [c]: !data.prefs[g][c] } } });
  const test = async () => {
    try {
      const r = await post<{ status: string }>("/api/push/test");
      setMsg(r.status === "sent" ? "Probna obavijest je poslana." : `Nije poslano (${r.status}). Razlog je u dnevniku obavijesti.`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Greška");
    }
  };
  const { push, email } = data.channels;

  return (
    <Card className="notify-channels">
      <h3 data-testid="notify-channels">Kamo stižu obavijesti</h3>
      <p className="muted small" style={{ marginTop: 0 }}>
        Za svaku vrstu odaberi mobitel / računalo (push) i/ili e-mail. Signali i ocjene su informativni, nisu financijski savjet.
      </p>
      <div className="nc-master" data-testid="email-switch">
        <div>
          <b>Obavijesti na e-mail</b>
          <small className="muted">
            {email.address ? <>Šalju se na <b>{email.address}</b> (e-mail s kojim si se registrirao).</> : "Račun još nema e-mail: postavi ga u Profil."}
          </small>
        </div>
        <button type="button" role="switch" aria-checked={data.email_on} aria-label="Obavijesti na e-mail"
          className={`nc-switch ${data.email_on ? "on" : ""}`} disabled={save.isPending}
          onClick={() => save.mutate({ email_on: !data.email_on })}>
          <span>{data.email_on ? "Uključeno" : "Isključeno"}</span>
        </button>
      </div>
      <div className="nc-grid" role="table" aria-label="Kanali obavijesti">
        <div className="nc-row nc-head" role="row">
          <span role="columnheader">Vrsta</span>
          {CH.map((c) => <span key={c.key} role="columnheader">{c.label}</span>)}
        </div>
        {data.groups.map((g) => (
          <div className="nc-row" role="row" key={g.key}>
            <span role="cell"><b>{g.name}</b><small className="muted">{g.desc}</small></span>
            {CH.map((c) => (
              <span role="cell" key={c.key}>
                <label className="nc-check">
                  <input type="checkbox" aria-label={`${g.name}: ${c.label}`}
                    checked={data.prefs[g.key][c.key] && (c.key !== "email" || data.email_on)}
                    disabled={save.isPending || (c.key === "email" && !data.email_on)} onChange={() => toggle(g.key, c.key)} />
                  <span className="nc-mobile-label">{c.label}</span>
                </label>
              </span>
            ))}
          </div>
        ))}
      </div>
      <ul className="nc-status small">
        <li>
          <b>Mobitel i računalo:</b>{" "}
          {!push.ready ? "server još nema push ključeve (VAPID)." : push.devices ? `uključeno na ${push.devices} ${push.devices === 1 ? "uređaju" : "uređaja"}.` : "još ni na jednom uređaju: uključi push na svakom uređaju (Push obavijesti ispod)."}
        </li>
        <li>
          <b>E-mail:</b>{" "}
          {!data.email_on ? "isključen." : email.ready && email.address ? <>stiže na {email.address}.</> : email.note}
        </li>
      </ul>
      <button className="btn" type="button" onClick={test}>Pošalji probnu obavijest</button>
      {msg ? <p className="muted small" role="status">{msg}</p> : null}
    </Card>
  );
}

/** Elementi za vijesti i kupi / prodaj obavijesti: favoriti + (automatski) dionice iz portfelja. */
export function FollowedCard() {
  if (isGuest()) return null;
  return <Card><Followed /></Card>;
}

function Followed() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["favorites"], queryFn: () => api<{ symbols: string[] }>("/api/favorites") });
  const [err, setErr] = useState<string | null>(null);
  const add = useMutation({
    mutationFn: (s: string) => post(`/api/favorites/${encodeURIComponent(s)}`),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ["favorites"] }); },
    onError: (e) => setErr(e instanceof Error ? e.message : "Greška"),
  });
  const rm = useMutation({
    mutationFn: (s: string) => del(`/api/favorites/${encodeURIComponent(s)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["favorites"] }),
  });
  return (
    <div className="nc-followed" data-testid="followed">
      <h3>Elementi koje pratiš</h3>
      <p className="muted small" style={{ marginTop: 0 }}>
        Za njih stižu važne vijesti (što vijest znači i trenutna ocjena kupi / drži / prodaj) i obavijest kad se ocjena
        promijeni. Dionice iz portfelja prate se same.
      </p>
      <div className="row wrap" style={{ gap: 6, marginBottom: 10 }}>
        {(data?.symbols ?? []).map((s) => (
          <span className="chip" key={s}>
            {s}
            <button type="button" className="linkish" aria-label={`Makni ${s}`} onClick={() => rm.mutate(s)}>×</button>
          </span>
        ))}
        {data && !data.symbols.length ? <span className="muted small">još ništa: dodaj npr. NVDA</span> : null}
      </div>
      <SymbolSearch value="" placeholder="Dodaj element: NVDA, AAPL, zlato, bitcoin…" onPick={(s) => add.mutate(s)} />
      {err ? <p className="small" role="alert" style={{ color: "var(--red)" }}>{err}</p> : null}
    </div>
  );
}
