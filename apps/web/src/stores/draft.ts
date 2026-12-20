import { draftOwnerId } from './session';

/**
 * 未发送草稿：只放当前 tab 的 sessionStorage，短 TTL，不含 token。
 * 草稿记下归属账号（从未登录或已主动退出时写的草稿归属为 null）：
 * - 会话失效时保留并仍归上一个账号，同一账号重新登录后恢复（规范 §6.1 SESSION_REVOKED“草稿已保留”）；
 * - 换成别的账号时丢弃；主动退出时清空（技术栈 §4）。
 */
const KEY = 'llm-chat-draft';
export const DRAFT_TTL_MS = 30 * 60 * 1000;

interface Stored {
  text: string;
  savedAt: number;
  owner: number | null;
}

function read(now: number): Stored | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return null;
    const v = JSON.parse(raw) as Partial<Stored>;
    if (
      typeof v.text !== 'string' ||
      typeof v.savedAt !== 'number' ||
      now - v.savedAt > DRAFT_TTL_MS
    ) {
      sessionStorage.removeItem(KEY);
      return null;
    }
    return {
      text: v.text,
      savedAt: v.savedAt,
      owner: typeof v.owner === 'number' ? v.owner : null,
    };
  } catch {
    return null;
  }
}

export function saveDraft(text: string, owner: number | null = draftOwnerId(), now = Date.now()) {
  try {
    if (!text.trim()) {
      sessionStorage.removeItem(KEY);
      return;
    }
    sessionStorage.setItem(KEY, JSON.stringify({ text, savedAt: now, owner } satisfies Stored));
  } catch {
    /* ignore */
  }
}

/** 读当前账号可见的草稿：未登录时写的草稿谁都能恢复，别的账号的草稿不可见 */
export function loadDraft(viewer: number | null = draftOwnerId(), now = Date.now()): string | null {
  const v = read(now);
  if (!v) return null;
  if (v.owner != null && v.owner !== viewer) return null;
  return v.text;
}

/** 换成另一个账号后：丢掉不属于新账号的草稿（未登录时写的保留） */
export function discardForeignDraft(viewer: number | null, now = Date.now()) {
  const v = read(now);
  if (v && v.owner != null && v.owner !== viewer) clearDraft();
}

export function clearDraft() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
