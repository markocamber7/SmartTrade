/** Gost (bez prijave): aplikacija se puni DEMO snimkom (sintetičke cijene iz DEMO načina backenda, bez live izvora).
 *  Ništa se ne šalje serveru; radnje koje mijenjaju podatke traže prijavu. */

export const GUEST_MSG = "Demo način: za ovo se prijavi ili otvori besplatan račun.";
export const DEMO_MISS = "U demo načinu ovaj podatak nije dostupan. Prijavi se za live podatke.";

let snap: Promise<Record<string, unknown>> | null = null;

function load(): Promise<Record<string, unknown>> {
  snap ??= fetch("/demo/snapshot.json")
    .then((r) => (r.ok ? (r.json() as Promise<Record<string, unknown>>) : {}))
    .catch(() => ({}));
  return snap;
}

/** Answer for a GET path from the snapshot: exact path + query, else the same path without a query; never another
 *  element's data (a different query is not substituted). */
export async function demoGet(path: string): Promise<unknown> {
  const s = await load();
  if (path in s) return structuredClone(s[path]);
  const bare = path.split("?")[0];
  if (bare !== path && bare in s) return structuredClone(s[bare]);
  return undefined;
}
