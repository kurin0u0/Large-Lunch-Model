/**
 * 未发送草稿：只放当前 tab 的 sessionStorage，短 TTL，不含 token。
 * 退出登录或切换账号时清空（技术栈 §4）。
 */
const KEY = 'llm-chat-draft';
export const DRAFT_TTL_MS = 30 * 60 * 1000;

interface Stored {
  text: string;
  savedAt: number;
}

export function saveDraft(text: string, now = Date.now()) {
  try {
    if (!text.trim()) {
      sessionStorage.removeItem(KEY);
      return;
    }
    sessionStorage.setItem(KEY, JSON.stringify({ text, savedAt: now } satisfies Stored));
  } catch {
    /* ignore */
  }
}

export function loadDraft(now = Date.now()): string | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return null;
    const v = JSON.parse(raw) as Stored;
    if (typeof v.text !== 'string' || now - v.savedAt > DRAFT_TTL_MS) {
      sessionStorage.removeItem(KEY);
      return null;
    }
    return v.text;
  } catch {
    return null;
  }
}

export function clearDraft() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
