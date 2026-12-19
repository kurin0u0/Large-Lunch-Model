import type { ConversationDetail, Profile, RecommendationResult, TokenVO } from '@/api/types';
import { getScenario } from './scenario';

/**
 * Mock 后端的内存状态。Refresh Cookie 在真实后端是 HttpOnly，这里只能用 sessionStorage 里的
 * 一个“模拟 Cookie”（只存邮箱，不存任何 token）来模拟“刷新页面后静默恢复登录”。
 */
const COOKIE = 'llm-mock-cookie';
const DAILY_LIMIT = 20;

interface MockUser {
  id: number;
  password: string;
  verified: boolean;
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

function seedConversations(): ConversationDetail[] {
  const created = new Date(Date.now() - 3600_000).toISOString();
  const expires = new Date(Date.now() + 30 * 86_400_000).toISOString();
  return [
    {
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

export const mockDb = {
  users: new Map<string, MockUser>([
    ['demo@example.com', { id: 1, password: 'lunch1234', verified: true }],
  ]),
  codes: new Map<string, string>(),
  tokens: new Map<string, string>(),
  conversations: seedConversations(),
  requests: 7,
  active: 0,
  changedServed: false,
  refreshRetried: false,

  issue(email: string): TokenVO {
    const token = `mock-access-${Math.random().toString(36).slice(2)}`;
    this.tokens.set(token, email);
    writeCookie(email);
    return { accessToken: token, expiresIn: 900, user: this.profile(email) };
  },
  cookieEmail(): string | null {
    const e = readCookie();
    return e && this.users.has(e) ? e : null;
  },
  logout() {
    writeCookie(null);
    this.tokens.clear();
  },
  emailForToken(header: string | null): string | null {
    const t = (header ?? '').replace(/^Bearer\s+/, '');
    return this.tokens.get(t) ?? null;
  },
  userForToken(token: string): MockUser | null {
    const email = this.tokens.get(token);
    return email ? (this.users.get(email) ?? null) : null;
  },
  profile(email: string): Profile {
    const u = this.users.get(email);
    return { id: u?.id ?? 0, email, emailVerified: u?.verified ?? false, roles: ['ROLE_USER'] };
  },
  usage() {
    const d = new Date();
    d.setUTCHours(24, 0, 0, 0);
    const quota = getScenario().chat === 'quota';
    return {
      requests: quota ? DAILY_LIMIT : this.requests,
      limit: DAILY_LIMIT,
      reset_at: d.toISOString(),
      active: getScenario().chat === 'concurrency' ? 1 : this.active,
    };
  },
  secondsToUtcMidnight() {
    const d = new Date();
    d.setUTCHours(24, 0, 0, 0);
    return Math.round((d.getTime() - Date.now()) / 1000);
  },
  createConversation(title: string) {
    const now = new Date();
    const c = {
      id: `conv-${Math.random().toString(36).slice(2, 8)}`,
      title,
      version: 0,
      createdAt: now.toISOString(),
      expiresAt: new Date(now.getTime() + 30 * 86_400_000).toISOString(),
    };
    this.conversations.unshift({ conversation: c, turns: [] });
    return c;
  },
  recordRequest(conversationId: string, message: string): string {
    this.requests += 1;
    const c = this.conversations.find((x) => x.conversation.id === conversationId);
    const rid = `req-${conversationId}-${this.requests}`;
    if (!c) return rid;
    c.conversation.version += 1;
    c.turns.push({
      requestId: rid,
      version: c.conversation.version,
      message,
      state: 'PENDING',
      result: null,
    });
    return rid;
  },
  completeRequest(conversationId: string, result: RecommendationResult) {
    const c = this.conversations.find((x) => x.conversation.id === conversationId);
    const t = c?.turns[c.turns.length - 1];
    if (t) {
      t.state = 'COMPLETED';
      t.result = result;
    }
  },
  reset() {
    this.users = new Map([['demo@example.com', { id: 1, password: 'lunch1234', verified: true }]]);
    this.codes.clear();
    this.tokens.clear();
    this.conversations = seedConversations();
    this.requests = 7;
    this.active = 0;
    this.changedServed = false;
    this.refreshRetried = false;
    writeCookie(null);
  },
};
