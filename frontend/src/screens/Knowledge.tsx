import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { PageHead, Panel, Unverified } from "../components/Shell";
import { api, ApiError, DISCLAIMER, post, upload } from "../lib/api";

interface Source { id: number; name: string; platform: string; url: string | null; note: string | null; active: boolean; docs: number }
interface Doc { id: number; title: string; author: string | null; url: string | null; kind: string; concepts: string[]; missing_blocks: string[]; chars: number; writeup: string | null; created_at: string | null }
interface Cell { n: number; mean_r: number | null; win: number | null }
interface Variant { params: Record<string, unknown>; config_id: string; cells: Record<string, Cell>; n: number; mean_r: number | null; win: number | null; p: number; cells_ok: boolean; fdr_ok?: boolean }
interface Idea {
  id: number; title: string; family: string; concepts: string[]; rules: string[]; n_variants: number; status: string; status_hr: string;
  best: Variant | null; passed_variants: string[]; error: string | null; doc_id: number | null; tested_at: string | null;
}
interface KB {
  sources: Source[]; docs: Doc[]; ideas: Idea[]; counts: { queued: number; rejected: number; passed: number };
  youtube_api: boolean; claude: boolean; report: { at: string; lines: string[] } | null; protocol: string; note: string;
}
interface Concept { key: string; name: string; hr: string; block: string | null; authors: string[]; status: string }
interface AddResult { id: number; concepts: string[]; new_ideas: string[]; missing_blocks: string[]; writeup: string; claude: boolean }

const KIND: Record<string, string> = { transcript: "transkript", description: "opis videa (API)", post: "objava / analiza", note: "bilješka", builtin: "ugrađeni sažetak" };
const ST: Record<string, string> = { queued: "amber", running: "amber", rejected: "red", passed: "green", error: "red" };

function r2(v: number | null | undefined) {
  return v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(2)} R`;
}

export function KnowledgeScreen() {
  const qc = useQueryClient();
  const [tab, setTab] = useState("add");
  const { data: kb, isLoading } = useQuery({ queryKey: ["kb"], queryFn: () => api<KB>("/api/knowledge"), refetchInterval: 20_000 });
  const run = useMutation({ mutationFn: () => post<{ job: string }>("/api/knowledge/run"), onSuccess: () => setTimeout(() => qc.invalidateQueries({ queryKey: ["kb"] }), 4000) });
  return (
    <>
      <PageHead eyebrow="LABORATORIJ · UČENJE IZ VIDEA I ANALIZA" title="Baza znanja"
        lead="Dodaj video (link + transkript), objavu ili screenshot analize s X-a. Lab prepozna pojmove, raspiše strategiju, napiše je kao kod od postojećih građevnih blokova, testira varijante i kombinacije na povijesnim podacima i ujutro javi što je prošlo. Pravi tradeovi tek nakon dokaza." />
      {kb?.report ? (
        <section className="panel" style={{ marginBottom: 16 }}>
          <div className="pb">
            <div className="eyebrow">JUTARNJI IZVJEŠTAJ · {new Date(kb.report.at).toLocaleString("hr-HR")}</div>
            {kb.report.lines.map((l, i) => <div key={i} className={i === 0 ? "" : "small muted"}>{l}</div>)}
          </div>
        </section>
      ) : null}
      <section className="panel">
        <div className="kpis">
          <div className="kpi"><div className="l">Izvori</div><div className="v">{kb?.sources.length ?? "—"}</div><div className="s">trejderi koje lab prati</div></div>
          <div className="kpi"><div className="l">Materijali</div><div className="v">{kb?.docs.length ?? "—"}</div><div className="s">videa, objave, bilješke</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--amber)" }}>Čeka test</div><div className="v">{kb?.counts.queued ?? "—"}</div><div className="s">radnik testira svaki sat</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--red)" }}>Odbačeno</div><div className="v">{kb?.counts.rejected ?? "—"}</div><div className="s">ne prolazi kriterije</div></div>
          <div className="kpi"><div className="l" style={{ color: "var(--green)" }}>Prošlo filtar</div><div className="v">{kb?.counts.passed ?? "—"}</div><div className="s">NEPOTVRĐENO</div></div>
        </div>
      </section>
      <div className="row between wrap" style={{ margin: "16px 0 10px", gap: 8 }}>
        <div className="seg">
          {[["add", "Dodaj video / analizu"], ["ideas", "Strategije i backtest"], ["docs", "Materijali"], ["dict", "Rječnik pojmova"], ["sources", "Trejderi"]].map(([k, l]) => (
            <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>
          ))}
        </div>
        <button className="btn" disabled={run.isPending} onClick={() => run.mutate()}>{run.isPending ? "Pokrećem…" : "Testiraj sad sve na čekanju"}</button>
      </div>
      {isLoading ? <div className="nodata">Učitavam…</div> : null}
      {kb && tab === "add" ? <AddPanel kb={kb} /> : null}
      {kb && tab === "ideas" ? <IdeasPanel ideas={kb.ideas} protocol={kb.protocol} /> : null}
      {kb && tab === "docs" ? <DocsPanel docs={kb.docs} /> : null}
      {tab === "dict" ? <DictPanel /> : null}
      {kb && tab === "sources" ? <SourcesPanel kb={kb} /> : null}
      <div className="dim small" style={{ marginTop: 12 }}>{kb?.note} {DISCLAIMER}</div>
    </>
  );
}

function AddPanel({ kb }: { kb: KB }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ url: "", title: "", text: "", kind: "transcript", source_id: "" });
  const [img, setImg] = useState<File | null>(null);
  const [res, setRes] = useState<AddResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const done = (r: AddResult) => { setRes(r); setErr(null); qc.invalidateQueries({ queryKey: ["kb"] }); };
  const fail = (e: unknown) => setErr(e instanceof ApiError ? e.message : "Greška");
  const add = useMutation({
    mutationFn: () => post<AddResult>("/api/knowledge/docs", { ...f, url: f.url || null, source_id: f.source_id ? Number(f.source_id) : null }),
    onSuccess: done, onError: fail,
  });
  const file = useMutation({
    mutationFn: (fl: File) => {
      const fd = new FormData();
      fd.append("file", fl);
      if (f.source_id) fd.append("source_id", f.source_id);
      if (f.url) fd.append("url", f.url);
      return upload<AddResult>("/api/knowledge/upload", fd);
    },
    onSuccess: done, onError: fail,
  });
  const image = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", img as File);
      fd.append("note", f.text);
      if (f.source_id) fd.append("source_id", f.source_id);
      if (f.url) fd.append("url", f.url);
      return upload<AddResult>("/api/knowledge/image", fd);
    },
    onSuccess: done, onError: fail,
  });
  return (
    <div className="grid g2">
      <Panel title="Novi materijal" sub="video s YouTubea, objava ili analiza s X-a, tvoje bilješke">
        <div style={{ display: "grid", gap: 10 }}>
          <div><label>Link (YouTube / X, nije obavezno)</label><input value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} placeholder="https://www.youtube.com/watch?v=… ili https://x.com/…" /></div>
          <div className="row wrap" style={{ gap: 10 }}>
            <div style={{ flex: 1, minWidth: 180 }}><label>Trejder</label>
              <select value={f.source_id} onChange={(e) => setF({ ...f, source_id: e.target.value })}>
                <option value="">ja / ostalo</option>
                {kb.sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div style={{ flex: 1, minWidth: 160 }}><label>Vrsta</label>
              <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
                <option value="transcript">transkript videa</option><option value="post">objava / analiza (X)</option><option value="note">moja bilješka</option>
              </select>
            </div>
          </div>
          <div><label>Naslov (nije obavezno)</label><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="npr. ICT Silver Bullet objašnjenje" /></div>
          <div><label>Tekst: transkript / objava / opis analize</label>
            <textarea rows={9} value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} style={{ width: "100%", fontFamily: "inherit" }}
              placeholder="Zalijepi transkript (YouTube: ⋯ ispod videa → Prikaži transkript → označi sve → kopiraj) ili tekst objave s X-a." />
          </div>
          <div className="row wrap" style={{ gap: 8 }}>
            <button className="btn primary" disabled={add.isPending} onClick={() => add.mutate()}>{add.isPending ? "Analiziram…" : "Analiziraj i napiši strategiju"}</button>
            <label className="btn" style={{ cursor: "pointer" }}>
              Učitaj .srt / .txt
              <input type="file" accept=".srt,.vtt,.txt,.md" style={{ display: "none" }} onChange={(e) => e.target.files?.[0] && file.mutate(e.target.files[0])} />
            </label>
          </div>
          <div style={{ borderTop: "1px solid var(--line)", paddingTop: 10 }}>
            <label>Screenshot analize s grafom (X, TradingView)</label>
            <div className="row wrap" style={{ gap: 8 }}>
              <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setImg(e.target.files?.[0] ?? null)} />
              <button className="btn" disabled={!img || image.isPending} onClick={() => image.mutate()}>{image.isPending ? "Čitam sliku…" : "Analiziraj sliku"}</button>
            </div>
            <div className="dim small">{kb.claude ? "Sliku čita Claude (tvoj ANTHROPIC_API_KEY)." : "Za čitanje slika treba ANTHROPIC_API_KEY u .env; bez njega opiši analizu tekstom."}</div>
          </div>
          {err ? <div className="summary bad">{err}</div> : null}
        </div>
      </Panel>
      <Panel title="Što je lab izvukao" sub={res ? (res.claude ? "pojmovi + raspis (Claude)" : "pojmovi iz rječnika") : "dodaj materijal"}>
        {res ? (
          <div style={{ display: "grid", gap: 10 }}>
            <div><div className="eyebrow">POJMOVI</div>{res.concepts.length ? res.concepts.map((c) => <span key={c} className="tag" style={{ margin: 2 }}>{c}</span>) : <span className="dim">nijedan pojam iz rječnika</span>}</div>
            <div><div className="eyebrow">RASPIS STRATEGIJE</div><div className="small" style={{ whiteSpace: "pre-wrap" }}>{res.writeup}</div></div>
            <div><div className="eyebrow">NOVE STRATEGIJE ZA BACKTEST</div>
              {res.new_ideas.length ? res.new_ideas.map((t) => <div key={t} className="small">• {t} <span className="tag amber">čeka backtest</span></div>) : <div className="dim small">nema novih (iste su već u labu ili nema građevnog bloka)</div>}
            </div>
            {res.missing_blocks.length ? <div className="summary bad small">Nema još koda za: {res.missing_blocks.join(", ")} — ti dijelovi se ne testiraju dok se ne napiše detektor (pošalji mi transkript pa ga dopišem).</div> : null}
          </div>
        ) : (
          <div className="small muted" style={{ display: "grid", gap: 6 }}>
            <div>1. Lab pronađe pojmove (sweep, FVG, MSS, OTE, RSI, MACD, proboj…) i raspiše pravila.</div>
            <div>2. Pravila pretvori u kod od postojećih detektora i napravi varijante: sesija, likvidnost, ulaz, izlaz, filtar dnevnog biasa.</div>
            <div>3. Radnik testira na EURUSD/GBPUSD 2022–2024 s troškovima (svaki sat, cijelu noć) i ujutro u 07:05 pošalje izvještaj.</div>
            <div>4. Samo što prođe kriterije smije u „Automatiziraj“ — i tada daje samo signale, nikad naloge.</div>
            <div className="dim">{kb.youtube_api ? "YouTube API ključ: uključen (naslov i opis videa dodaju se sami)." : "Bez YOUTUBE_API_KEY lab ne vidi nove videe sam; zalijepi transkript."}</div>
          </div>
        )}
      </Panel>
    </div>
  );
}

function IdeasPanel({ ideas, protocol }: { ideas: Idea[]; protocol: string }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const auto = useMutation({
    mutationFn: ({ id, cid }: { id: number; cid: string }) => post(`/api/knowledge/ideas/${id}/automate`, { config_id: cid }),
    onSuccess: () => setMsg("Aktivirano kao strategija za signale (NEPOTVRĐENO). Nalozi se nikad ne šalju."),
    onError: (e) => setMsg(e instanceof ApiError ? e.message : "Greška"),
  });
  const retest = useMutation({ mutationFn: (id: number) => post(`/api/knowledge/ideas/${id}/retest`), onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }) });
  return (
    <Panel title="Strategije iz materijala" sub={protocol}>
      {msg ? <div className="summary" style={{ marginBottom: 8 }}>{msg}</div> : null}
      {ideas.length === 0 ? <div className="nodata">Još nema strategija — dodaj video ili analizu.</div> : null}
      <table className="t">
        <thead><tr><th>Strategija</th><th>Pojmovi</th><th className="n">Varijanti</th><th className="n">Najbolja Ø R</th><th className="n">n</th><th>Status</th><th /></tr></thead>
        <tbody>
          {ideas.map((i) => (
            <Fragment key={i.id}>
              <tr style={{ cursor: "pointer" }} onClick={() => setOpen(open === i.id ? null : i.id)}>
                <td>{i.title} <span className="dim mono small">{i.family}</span></td>
                <td className="small muted" style={{ whiteSpace: "normal", maxWidth: 260 }}>{i.concepts.join(", ")}</td>
                <td className="n">{i.n_variants}</td>
                <td className={`n ${(i.best?.mean_r ?? 0) > 0 ? "up" : "down"}`}>{r2(i.best?.mean_r)}</td>
                <td className="n">{i.best?.n ?? "—"}</td>
                <td><span className={`tag ${ST[i.status] ?? ""}`}>{i.status_hr}</span></td>
                <td className="dim small">{open === i.id ? "▲" : "▼"}</td>
              </tr>
              {open === i.id ? (
                <tr><td colSpan={7} style={{ whiteSpace: "normal" }}>
                  <div className="grid g2" style={{ gap: 12 }}>
                    <div>
                      <div className="eyebrow">PRAVILA (KAKO JE NAPISANO U KODU)</div>
                      {i.rules.map((r, k) => <div key={k} className="small">{k + 1}. {r}</div>)}
                      {i.error ? <div className="summary bad small">{i.error}</div> : null}
                      <div className="row" style={{ gap: 6, marginTop: 8 }}><button className="btn" onClick={() => retest.mutate(i.id)}>Testiraj ponovno</button></div>
                    </div>
                    <div>
                      <div className="eyebrow">NAJBOLJA VARIJANTA PO ĆELIJAMA</div>
                      {i.best ? (
                        <>
                          <div className="mono small dim" style={{ marginBottom: 4 }}>{Object.entries(i.best.params).map(([k, v]) => `${k}=${String(v)}`).join(" · ")}</div>
                          <table className="t"><tbody>
                            {Object.entries(i.best.cells).map(([k, c]) => (
                              <tr key={k}><td className="small">{k}</td><td className="n small">n={c.n}{c.n < 30 ? " (<30)" : ""}</td><td className={`n small ${(c.mean_r ?? 0) > 0 ? "up" : "down"}`}>{r2(c.mean_r)}</td><td className="n small">{c.win === null ? "—" : `${Math.round(c.win * 100)} %`}</td></tr>
                            ))}
                          </tbody></table>
                          <div className="dim small">p = {i.best.p.toFixed(4)} · {i.best.cells_ok ? "sve ćelije OK" : "ne prolazi: treba n ≥ 30 i Ø R > 0 u svakoj ćeliji"}{i.best.fdr_ok === false ? " · ne prolazi BH-FDR" : ""}</div>
                        </>
                      ) : <div className="dim small">još nije testirano</div>}
                      {i.passed_variants.length ? (
                        <div style={{ marginTop: 8 }}>
                          <Unverified />{" "}
                          <button className="btn primary" onClick={() => auto.mutate({ id: i.id, cid: i.passed_variants[0] })}>Automatiziraj (samo signali)</button>
                        </div>
                      ) : i.status === "rejected" ? <div className="dim small" style={{ marginTop: 8 }}>Automatizacija nije dopuštena: strategija nije dokazana na podacima.</div> : null}
                    </div>
                  </div>
                </td></tr>
              ) : null}
            </Fragment>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function DocsPanel({ docs }: { docs: Doc[] }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState<number | null>(null);
  const rm = useMutation({ mutationFn: (id: number) => api(`/api/knowledge/docs/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }) });
  return (
    <Panel title="Materijali" sub="što je lab pročitao">
      {docs.map((d) => (
        <div key={d.id} style={{ borderBottom: "1px solid var(--line)", padding: "8px 0" }}>
          <div className="row between wrap" style={{ gap: 6 }}>
            <div>
              <b style={{ cursor: "pointer" }} onClick={() => setOpen(open === d.id ? null : d.id)}>{d.title}</b>{" "}
              <span className="tag">{KIND[d.kind] ?? d.kind}</span> <span className="dim small">{d.author ?? ""}</span>
              {d.url ? <> · <a href={d.url} target="_blank" rel="noreferrer noopener" className="small">otvori</a></> : null}
            </div>
            <button className="btn" onClick={() => rm.mutate(d.id)}>Obriši</button>
          </div>
          <div className="small muted">{d.concepts.join(", ") || "nema prepoznatih pojmova"}</div>
          {open === d.id && d.writeup ? <div className="small" style={{ whiteSpace: "pre-wrap", marginTop: 6 }}>{d.writeup}</div> : null}
        </div>
      ))}
    </Panel>
  );
}

function DictPanel() {
  const { data } = useQuery({ queryKey: ["kb", "dict"], queryFn: () => api<{ concepts: Concept[] }>("/api/knowledge/dictionary") });
  return (
    <Panel title="Rječnik pojmova" sub="„usuglašeno“ = više izvora koristi pojam, NE znači da je profitabilan">
      <table className="t">
        <thead><tr><th>Pojam</th><th>Značenje</th><th>Kod (građevni blok)</th><th>Izvori</th></tr></thead>
        <tbody>
          {(data?.concepts ?? []).map((c) => (
            <tr key={c.key}>
              <td>{c.name}</td>
              <td className="small muted" style={{ whiteSpace: "normal" }}>{c.hr}</td>
              <td className="mono small" style={{ whiteSpace: "normal" }}>{c.block ?? <span className="down">još nema — ne testira se</span>}</td>
              <td className="small" style={{ whiteSpace: "normal" }}><span className={`tag ${c.status === "usuglašeno" ? "green" : c.status === "jedan izvor" ? "amber" : ""}`}>{c.status}</span> <span className="dim">{c.authors.join(", ")}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

function SourcesPanel({ kb }: { kb: KB }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ name: "", platform: "youtube", url: "" });
  const [err, setErr] = useState<string | null>(null);
  const add = useMutation({
    mutationFn: () => post("/api/knowledge/sources", { ...f, url: f.url || null }),
    onSuccess: () => { setF({ name: "", platform: "youtube", url: "" }); setErr(null); qc.invalidateQueries({ queryKey: ["kb"] }); },
    onError: (e) => setErr(e instanceof ApiError ? e.message : "Greška"),
  });
  const toggle = useMutation({ mutationFn: (s: Source) => api(`/api/knowledge/sources/${s.id}?active=${!s.active}`, { method: "PUT" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }) });
  return (
    <div className="grid g2">
      <Panel title="Trejderi koje lab prati">
        <table className="t"><tbody>
          {kb.sources.map((s) => (
            <tr key={s.id}>
              <td>{s.name} <span className="dim small">{s.platform}</span><div className="small muted" style={{ whiteSpace: "normal" }}>{s.note}</div></td>
              <td className="n">{s.docs} mat.</td>
              <td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer noopener" className="small">otvori</a> : null}</td>
              <td><button className="btn" onClick={() => toggle.mutate(s)}>{s.active ? "prati" : "pauzirano"}</button></td>
            </tr>
          ))}
        </tbody></table>
      </Panel>
      <Panel title="Dodaj trejdera">
        <div style={{ display: "grid", gap: 8 }}>
          <div><label>Ime</label><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
          <div><label>Platforma</label><select value={f.platform} onChange={(e) => setF({ ...f, platform: e.target.value })}><option value="youtube">YouTube</option><option value="x">X</option><option value="other">ostalo</option></select></div>
          <div><label>Link kanala (nije obavezno; youtube.com/channel/UC… omogućuje točno praćenje)</label><input value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></div>
          <button className="btn primary" disabled={f.name.length < 2} onClick={() => add.mutate()}>Dodaj</button>
          {err ? <div className="summary bad">{err}</div> : null}
          <div className="dim small">YouTube: s YOUTUBE_API_KEY lab svaku noć sam doda naslove i opise novih videa (službeni API). Transkripte i objave s X-a dodaješ ti — automatsko skidanje sa stranica nije dopušteno njihovim uvjetima.</div>
        </div>
      </Panel>
    </div>
  );
}
