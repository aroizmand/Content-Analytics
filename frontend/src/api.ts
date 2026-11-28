import { useEffect, useState, useCallback } from "react";

const cache = new Map<string, any>();

export async function getJSON<T = any>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

export async function postJSON(path: string, body: any) {
  // X-HQ-Client is required by the API for all writes (blocks cross-site requests to localhost).
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-HQ-Client": "dashboard" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}

export async function deleteJSON(path: string) {
  const r = await fetch(path, { method: "DELETE", headers: { "X-HQ-Client": "dashboard" } });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}

/** Fetch once per path (cached for the session); `reload` bypasses the cache. */
export function useApi<T = any>(path: string | null) {
  const [data, setData] = useState<T | null>(path ? cache.get(path) ?? null : null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(
    (force = false) => {
      if (!path) return;
      if (!force && cache.has(path)) { setData(cache.get(path)); return; }
      getJSON<T>(path)
        .then((d) => { cache.set(path, d); setData(d); setError(null); })
        .catch((e) => setError(String(e)));
    },
    [path]
  );
  useEffect(() => { load(); }, [load]);
  return { data, error, reload: () => load(true) };
}

export function invalidate(prefix: string) {
  for (const k of [...cache.keys()]) if (k.startsWith(prefix)) cache.delete(k);
}
