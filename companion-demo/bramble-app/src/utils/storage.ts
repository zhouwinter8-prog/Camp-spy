import 'expo-sqlite/localStorage/install';

type Listener = () => void;
const listeners = new Map<string, Set<Listener>>();
const snapshots = new Map<string, { raw: string | null; value: unknown }>();

export function storageScope(): string { return (globalThis as typeof globalThis & { __TRIAL_USER_ID__?: string }).__TRIAL_USER_ID__ || ''; }
function scoped(key: string): string { const id=storageScope(); return id ? `trial:${id}:${key}` : key; }
export const storage = {
  get<T>(key: string, defaultValue: T): T {
    key=scoped(key);
    let raw: string | null = null;
    try {
      raw = localStorage.getItem(key);
    } catch {
      return defaultValue;
    }
    const previous = snapshots.get(key);
    if (previous && previous.raw === raw) return previous.value as T;
    let value: T = defaultValue;
    if (raw) {
      try {
        value = JSON.parse(raw) as T;
      } catch {
        value = defaultValue;
      }
    }
    snapshots.set(key, { raw, value });
    return value;
  },

  set<T>(key: string, value: T): void {
    key=scoped(key);
    const raw = JSON.stringify(value);
    if (raw === undefined) return;
    if (localStorage.getItem(key) === raw) return;
    localStorage.setItem(key, raw);
    snapshots.set(key, { raw, value: JSON.parse(raw) as T });
    listeners.get(key)?.forEach((fn) => fn());
  },

  remove(key: string): void {
    key=scoped(key);
    localStorage.removeItem(key);
    snapshots.delete(key);
    listeners.get(key)?.forEach((fn) => fn());
  },

  subscribe(key: string, listener: Listener): () => void {
    key=scoped(key);
    if (!listeners.has(key)) listeners.set(key, new Set());
    listeners.get(key)!.add(listener);
    return () => {
      listeners.get(key)?.delete(listener);
    };
  },
};
