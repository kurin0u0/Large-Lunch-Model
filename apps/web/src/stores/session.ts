import { create } from 'zustand';
import type { Profile } from '@/api/types';

/**
 * 登录态只放内存（技术栈 §4：Access Token 严禁写入 localStorage / sessionStorage）。
 * Refresh Token 由后端以 HttpOnly Cookie 管理，前端看不到。
 */
export type SessionStatus = 'unknown' | 'anonymous' | 'authenticated';

interface SessionState {
  status: SessionStatus;
  accessToken: string | null;
  user: Profile | null;
  setSession: (token: string, user: Profile) => void;
  setUser: (user: Profile) => void;
  clear: () => void;
}

export const useSession = create<SessionState>((set) => ({
  status: 'unknown',
  accessToken: null,
  user: null,
  setSession: (accessToken, user) => set({ accessToken, user, status: 'authenticated' }),
  setUser: (user) => set({ user }),
  clear: () => set({ accessToken: null, user: null, status: 'anonymous' }),
}));
