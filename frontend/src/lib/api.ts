import { DEMO_MISS, GUEST_MSG, demoGet } from "./demo";

export const DISCLAIMER = "Informativno, nije financijski savjet.";

const TOKEN_KEY = "smarttrade_token";
const OUT_KEY = "smarttrade_logged_out"; // after "Odjava" the built-in token must not log the browser back in

function loggedOut(): boolean {
  try {
    return localStorage.getItem(OUT_KEY) === "1";
  } catch {
    return false;
  }
}

export function getToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) || (loggedOut() ? "" : (import.meta.env.VITE_API_TOKEN ?? ""));
  } catch {
    return import.meta.env.VITE_API_TOKEN ?? "";
  }
}

/** No login on this browser: the app shows the DEMO snapshot. */
export function isGuest(): boolean {
  return !getToken();
}

export function setToken(t: string): void {
  try {
    localStorage.setItem(TOKEN_KEY, t);
    localStorage.removeItem(OUT_KEY);
  } catch {
    /* storage unavailable */
  }
}

/** End this browser's login (the server forgets the session) and go to the login page. */
export async function logout(): Promise<void> {
  try {
    await fetch(`${BASE}/api/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${getToken()}` } });
  } catch {
    /* offline: still forget it locally */
  }
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.setItem(OUT_KEY, "1");
  } catch {
    /* storage unavailable */
  }
  window.location.assign("/");
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const BASE = import.meta.env.VITE_API_BASE ?? "";

const PREFILL: string = import.meta.env.VITE_API_TOKEN ?? "";

async function demoApi<T>(path: string, init: RequestInit): Promise<T> {
  if ((init.method ?? "GET").toUpperCase() !== "GET") throw new ApiError(401, GUEST_MSG);
  const body = await demoGet(path);
  if (body === undefined) throw new ApiError(404, DEMO_MISS);
  return body as T;
}

export async function api<T>(path: string, init: RequestInit = {}, retried = false): Promise<T> {
  if (isGuest()) return demoApi<T>(path, init);
  const sent = getToken();
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${sent}`,
      ...(init.headers ?? {}),
    },
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* ignore */
    }
    // a stale token saved in this browser: fall back to the one this local install was built with, once
    // (many requests start at once with the stale token, so compare with the token this request sent)
    if (res.status === 401 && !retried && PREFILL && sent !== PREFILL && !loggedOut()) {
      if (getToken() === sent) setToken(PREFILL);
      return api<T>(path, init, true);
    }
    if (res.status === 401 || (res.status === 429 && /token/i.test(String(msg)))) {
      window.dispatchEvent(new CustomEvent("st-auth", { detail: String(msg) }));
    }
    throw new ApiError(res.status, String(msg));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

/** multipart upload (the browser sets the boundary, so no JSON content type) */
export async function upload<T>(path: string, form: FormData): Promise<T> {
  if (isGuest()) throw new ApiError(401, GUEST_MSG);
  const res = await fetch(`${BASE}${path}`, { method: "POST", body: form, headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, String(msg));
  }
  return (await res.json()) as T;
}

/** authenticated download (CSV, Markdown): fetch with the token, then save the blob */
export async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(`${BASE}${path}`, { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
