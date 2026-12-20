import { uuid } from '@/lib/id';
import type { Profile, TokenVO } from './types';

/**
 * 同源多 tab 的登录协调（ADR 0018）：
 * Java 每次 refresh 都会轮换会话并立刻吊销旧 sid，别的 tab 手里的旧 Access Token 随即失效。
 * 因此拿到新 token 的 tab 用 BroadcastChannel 把它发给其他 tab（只在内存里传，不落盘），
 * 退出登录也走同一个频道。同一 tab 内的其他 channel 实例也会收到消息，用 tab id 过滤自己发的。
 */
const NAME = 'llm-auth';
const TAB = uuid();

export type AuthMessage =
  { type: 'session'; accessToken: string; user: Profile } | { type: 'logout' };

interface Envelope {
  from: string;
  msg: AuthMessage;
}

let sender: BroadcastChannel | null = null;

function channel(): BroadcastChannel | null {
  if (typeof BroadcastChannel === 'undefined') return null;
  sender ??= new BroadcastChannel(NAME);
  return sender;
}

function post(msg: AuthMessage) {
  try {
    channel()?.postMessage({ from: TAB, msg } satisfies Envelope);
  } catch {
    /* 频道不可用时退化为各 tab 各自刷新 */
  }
}

export function broadcastSession(tok: TokenVO) {
  post({ type: 'session', accessToken: tok.accessToken, user: tok.user });
}

export function broadcastLogout() {
  post({ type: 'logout' });
}

export function listenAuthChannel(handler: (msg: AuthMessage) => void): () => void {
  if (typeof BroadcastChannel === 'undefined') return () => {};
  const ch = new BroadcastChannel(NAME);
  ch.onmessage = (e: MessageEvent<Partial<Envelope>>) => {
    const env = e.data;
    if (!env || env.from === TAB || !env.msg) return;
    handler(env.msg);
  };
  return () => ch.close();
}
