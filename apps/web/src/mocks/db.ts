import type {
  ConversationDetail,
  Profile,
  RecommendationResult,
  RequestStatus,
  TokenVO,
} from '@/api/types';
import { getScenario } from './scenario';

/**
 * Mock 后端的内存状态，按 Java business-api 的基本不变量建模（P2-07）：
 * - 会话按用户隔离，别人的会话一律 404；
 * - 每次准入版本 +1，提交的 expectedConversationVersion 不对返回 409 VERSION_CONFLICT；
 * - 幂等键：同键同内容 replay 原请求，同键不同内容 409 IDEMPOTENCY_CONFLICT，准入前失败不占键；
 * - 空候选直接完成，不调用模型、不扣额度；
 * - refresh 轮换后旧 Access Token 立即失效（SESSION_REVOKED）。
 * Refresh Cookie 在真实后端是 HttpOnly，这里只能用 sessionStorage 里的“模拟 Cookie”（只存邮箱，不存 token）。
 */
const COOKIE = 'llm-mock-cookie';
export const DAILY_LIMIT = 20;
const DEMO_EMAIL = 'demo@example.com';

export interface MockUser {
  id: number;
  password: string;
  verified: boolean;
}

export type RequestState = 'ADMITTED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export interface LedgerEntry {
  requestId: string;
  owner: number;
  key: string;
  hash: string;
  conversationId: string;
  version: number;
  state: RequestState;
  errorCode: string | null;
  result: RecommendationResult | null;
}

interface MockConversation extends ConversationDetail {
  owner: number;
}

function readCookie(): string | null {
  try {
    return sessionStorage.getItem(COOKIE);
  } catch {
    return null;
  }
}

function writeCookie(email: string | null) {
  try {
    if (email) sessionStorage.setItem(COOKIE, email);
    else sessionStorage.removeItem(COOKIE);
  } catch {
    /* ignore */
  }
}

function seedUsers() {
  return new Map<string, MockUser>([
    [DEMO_EMAIL, { id: 1, password: 'lunch1234', verified: true }],
  ]);
}

function seedConversations(): MockConversation[] {
  const created = new Date(Date.now() - 3600_000).toISOString();
  const expires = new Date(Date.now() + 30 * 86_400_000).toISOString();
  return [
    {
      owner: 1,
      conversation: {
        id: 'conv-yesterday',
        title: '不想吃辣',
        version: 1,
        createdAt: created,
        expiresAt: expires,
      },
      turns: [
        {
          requestId: 'req-old',
          version: 1,
          message: '不想吃辣，便宜点的面',
          state: 'COMPLETED',
          // 历史结果失效：服务端把 result 置空
          result: null,
        },
      ],
    },
  ];
}

const TERMINAL: RequestState[] = ['COMPLETED', 'FAILED', 'CANCELLED'];
const rand = () => Math.random().toString(36).slice(2, 10);

export const mockDb = {
  users: seedUsers(),
  codes: new Map<string, string>(),
  /** access token → 邮箱 */
  tokens: new Map<string, string>(),
  /** 已被轮换或退出吊销的 token：再用返回 SESSION_REVOKED */
  revoked: new Set<string>(),
  conversations: seedConversations(),
  ledger: new Map<string, LedgerEntry>(),
  /** owner:key → requestId */
  keys: new Map<string, string>(),
  /** 用过的 Turnstile token（一次性） */
  usedTurnstile: new Set<string>(),
  /** 今日已计额度的次数（按用户） */
  billed: new Map<number, number>([[1, 7]]),
  changedServed: false,
  refreshRetried: false,

  /* ---------------- 账号 ---------------- */

  issue(email: string): TokenVO {
    const token = `mock-access-${rand()}${rand()}`;
    this.tokens.set(token, email);
    writeCookie(email);
    return { accessToken: token, expiresIn: 900, user: this.profile(email) };
  },
  /** refresh：轮换会话，同一邮箱的旧 token 立即失效（Java SessionManager.rotate） */
  rotate(email: string): TokenVO {
    this.revokeTokens(email);
    return this.issue(email);
  },
  revokeTokens(email: string) {
    for (const [t, e] of this.tokens) {
      if (e === email) {
        this.tokens.delete(t);
        this.revoked.add(t);
      }
    }
  },
  cookieEmail(): string | null {
    const e = readCookie();
    return e && this.users.has(e) ? e : null;
  },
  /** 退出：吊销当前 Cookie 对应的会话族 */
  logout() {
    const email = readCookie();
    if (email) this.revokeTokens(email);
    writeCookie(null);
  },
  /** 解析 Bearer：有效返回用户；被吊销返回 'revoked'；没有或无效返回 null */
  auth(header: string | null): { email: string; user: MockUser } | 'revoked' | null {
    const t = (header ?? '').replace(/^Bearer\s+/, '');
    if (!t) return null;
    if (this.revoked.has(t)) return 'revoked';
    const email = this.tokens.get(t);
    const user = email ? this.users.get(email) : undefined;
    return email && user ? { email, user } : null;
  },
  profile(email: string): Profile {
    const u = this.users.get(email);
    return { id: u?.id ?? 0, email, emailVerified: u?.verified ?? false, roles: ['ROLE_USER'] };
  },

  /* ---------------- 额度 ---------------- */

  active(uid: number): number {
    let n = 0;
    for (const e of this.ledger.values())
      if (e.owner === uid && !TERMINAL.includes(e.state)) n += 1;
    return n;
  },
  usage(uid: number) {
    const d = new Date();
    d.setUTCHours(24, 0, 0, 0);
    const sc = getScenario().chat;
    return {
      requests: sc === 'quota' ? DAILY_LIMIT : (this.billed.get(uid) ?? 0),
      limit: DAILY_LIMIT,
      reset_at: d.toISOString(),
      active: this.active(uid) + (sc === 'concurrency' ? 1 : 0),
    };
  },
  secondsToUtcMidnight() {
    const d = new Date();
    d.setUTCHours(24, 0, 0, 0);
    return Math.round((d.getTime() - Date.now()) / 1000);
  },

  /* ---------------- 会话 ---------------- */

  conversationsFor(uid: number): MockConversation[] {
    return this.conversations.filter((c) => c.owner === uid);
  },
  conversation(uid: number, id: string): MockConversation | null {
    return this.conversations.find((c) => c.owner === uid && c.conversation.id === id) ?? null;
  },
  createConversation(uid: number, title: string) {
    const now = new Date();
    const c = {
      id: `conv-${rand()}`,
      title,
      version: 0,
      createdAt: now.toISOString(),
      expiresAt: new Date(now.getTime() + 30 * 86_400_000).toISOString(),
    };
    this.conversations.unshift({ owner: uid, conversation: c, turns: [] });
    return c;
  },

  /* ---------------- 推荐请求账本（AdmissionLedger） ---------------- */

  /** begin：同键同内容 → replay；同键不同内容 → conflict；否则可以继续 */
  begin(
    uid: number,
    key: string,
    hash: string,
  ):
    | { kind: 'new' }
    | { kind: 'conflict' }
    | {
        kind: 'replay';
        entry: LedgerEntry;
      } {
    const rid = this.keys.get(`${uid}:${key}`);
    const entry = rid ? this.ledger.get(rid) : undefined;
    if (!entry) return { kind: 'new' };
    return entry.hash === hash ? { kind: 'replay', entry } : { kind: 'conflict' };
  },
  /** 会话里是否有进行中的请求（CONVERSATION_BUSY） */
  conversationBusy(uid: number, conversationId: string): boolean {
    for (const e of this.ledger.values())
      if (e.owner === uid && e.conversationId === conversationId && !TERMINAL.includes(e.state))
        return true;
    return false;
  },
  /** 准入：版本 +1、记一轮、占用幂等键；billed=false 时（空候选）不扣额度 */
  admit(
    uid: number,
    conv: MockConversation,
    key: string,
    hash: string,
    message: string,
    billed: boolean,
  ): LedgerEntry {
    conv.conversation.version += 1;
    const entry: LedgerEntry = {
      requestId: `req-${rand()}`,
      owner: uid,
      key,
      hash,
      conversationId: conv.conversation.id,
      version: conv.conversation.version,
      state: 'ADMITTED',
      errorCode: null,
      result: null,
    };
    this.ledger.set(entry.requestId, entry);
    this.keys.set(`${uid}:${key}`, entry.requestId);
    if (billed) this.billed.set(uid, (this.billed.get(uid) ?? 0) + 1);
    conv.turns.push({
      requestId: entry.requestId,
      version: entry.version,
      message,
      state: 'ADMITTED',
      result: null,
    });
    return entry;
  },
  /** 更新请求状态，同步到会话里的那一轮 */
  update(
    entry: LedgerEntry,
    patch: Partial<Pick<LedgerEntry, 'state' | 'errorCode' | 'result'>>,
  ): LedgerEntry {
    if (TERMINAL.includes(entry.state)) return entry;
    Object.assign(entry, patch);
    const conv = this.conversations.find((c) => c.conversation.id === entry.conversationId);
    const turn = conv?.turns.find((t) => t.requestId === entry.requestId);
    if (turn) {
      turn.state = entry.state;
      turn.result = entry.state === 'COMPLETED' ? entry.result : null;
    }
    return entry;
  },
  request(uid: number, requestId: string): LedgerEntry | null {
    const e = this.ledger.get(requestId);
    return e && e.owner === uid ? e : null;
  },
  status(e: LedgerEntry): RequestStatus {
    return {
      requestId: e.requestId,
      state: e.state,
      conversationVersion: e.version,
      errorCode: e.errorCode,
      reconciliationRequired: false,
      result: e.state === 'COMPLETED' ? e.result : null,
    };
  },

  reset() {
    this.users = seedUsers();
    this.codes.clear();
    this.tokens.clear();
    this.revoked.clear();
    this.conversations = seedConversations();
    this.ledger.clear();
    this.keys.clear();
    this.usedTurnstile.clear();
    this.billed = new Map([[1, 7]]);
    this.changedServed = false;
    this.refreshRetried = false;
    writeCookie(null);
  },
};
