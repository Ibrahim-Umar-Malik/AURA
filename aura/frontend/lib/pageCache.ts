/**
 * Remembers the last data each admin page loaded (for this browser tab), so returning to a page
 * shows it instantly while fresh numbers load in the background.
 */
const memory = new Map<string, unknown>();

export function peek<T>(key: string): T | undefined {
  return memory.get(key) as T | undefined;
}

export function remember<T>(key: string, data: T): T {
  memory.set(key, data);
  return data;
}
