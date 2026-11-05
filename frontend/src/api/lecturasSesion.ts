// Short-lived, opt-in GET sharing. No persistence; no business writes are cached.
type Entry = { promise: Promise<unknown>; expires: number };
const entries = new Map<string, Entry>();
let session = '';
export function invalidarLecturasSesion() { entries.clear(); session = ''; }
export function compartirLectura<T>(path: string, load: () => Promise<T>, ttl = 15_000): Promise<T> {
  const current = `${localStorage.getItem('kardex_access_token') ?? ''}:${localStorage.getItem('kardex_usuario') ?? ''}`;
  if (current !== session) { entries.clear(); session = current; }
  const previous = entries.get(path);
  if (previous && previous.expires > Date.now()) return previous.promise as Promise<T>;
  const entry: Entry = { promise: Promise.resolve(), expires: Infinity };
  entry.promise = load().then(value => { entry.expires = Date.now() + ttl; return value; }).catch(error => {
    if (entries.get(path) === entry) entries.delete(path);
    throw error;
  });
  entries.set(path, entry);
  return entry.promise as Promise<T>;
}
