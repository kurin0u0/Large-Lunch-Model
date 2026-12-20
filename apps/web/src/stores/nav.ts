/**
 * 返回状态（Sprint 1 §3.2）：记住上次搜索条件、店内搜索词与滚动位置，
 * 让“← 返回搜索结果（条件已保留）”“← 返回门店”回到原处。只存当前 tab 的 sessionStorage。
 */
const KEY = 'llm-nav';

interface NavState {
  lastSearch: string;
  menu: Record<string, { q: string; scrollY: number }>;
}

function read(): NavState {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) return JSON.parse(raw) as NavState;
  } catch {
    /* ignore */
  }
  return { lastSearch: '', menu: {} };
}

function write(s: NavState) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* ignore */
  }
}

export function rememberSearch(query: string) {
  write({ ...read(), lastSearch: query });
}

export function lastSearch(): string {
  return read().lastSearch;
}

export function rememberMenu(restaurantId: string, q: string, scrollY: number) {
  const s = read();
  write({ ...s, menu: { ...s.menu, [restaurantId]: { q, scrollY } } });
}

export function menuState(restaurantId: string): { q: string; scrollY: number } {
  return read().menu[restaurantId] ?? { q: '', scrollY: 0 };
}
