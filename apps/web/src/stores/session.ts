import { create } from 'zustand';
import type { Profile } from '@/api/types';

/**
 * 登录态只放内存（技术栈 §4：Access Token 严禁写入 localStorage / sessionStorage）。
 * Refresh Token 由后端以 HttpOnly Cookie 管理，前端看不到。
 *
 * epoch（身份纪元）：主动退出、或换成另一个账号时 +1。迟到的 refresh 结果、旧的聊天流、
 * 旧账号的私人缓存都用它判断是否已经过期（ADR 0018）。
 */
export type SessionStatus = 'unknown' | 'anonymous' | 'authenticated';

interface SessionState {
  status: SessionStatus;
  accessToken: string | null;
  user: Profile | null;
  epoch: number;
  /** 最近一次登录的用户 id。会话失效后仍保留，用来判断下次登录是不是同一个人 */
  lastUserId: number | null;
  setSession: (token: string, user: Profile) => void;
  setUser: (user: Profile) => void;
  /** 会话失效（不是用户主动退出）：清 token，保留 lastUserId，epoch 不变 */
  clear: () => void;
  /** 主动退出（本 tab 或其他 tab）：清 token、忘记账号，epoch + 1 */
  signOut: () => void;
}

export const useSession = create<SessionState>((set) => ({
  status: 'unknown',
  accessToken: null,
  user: null,
  epoch: 0,
  lastUserId: null,
  setSession: (accessToken, user) =>
    set((s) => ({
      accessToken,
      user,
      status: 'authenticated',
      lastUserId: user.id,
      epoch: s.lastUserId != null && s.lastUserId !== user.id ? s.epoch + 1 : s.epoch,
    })),
  setUser: (user) => set({ user }),
  clear: () => set({ accessToken: null, user: null, status: 'anonymous' }),
  signOut: () =>
    set((s) => ({
      accessToken: null,
      user: null,
      status: 'anonymous',
      lastUserId: null,
      epoch: s.epoch + 1,
    })),
}));

/** 当前登录用户 id；未登录为 null */
export function currentUserId(): number | null {
  return useSession.getState().user?.id ?? null;
}

/**
 * 草稿归属账号：当前登录账号；会话只是失效（不是主动退出）时仍算上一个账号，
 * 这样失效后继续输入的内容不会变成“谁登录都能看”的匿名草稿。
 */
export function draftOwnerId(): number | null {
  const s = useSession.getState();
  return s.user?.id ?? s.lastUserId;
}
