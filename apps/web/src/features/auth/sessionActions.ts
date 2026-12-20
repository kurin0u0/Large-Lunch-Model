import type { QueryClient } from '@tanstack/react-query';
import { authApi } from '@/api/account';
import { broadcastLogout, broadcastSession, listenAuthChannel } from '@/api/authChannel';
import type { TokenVO } from '@/api/types';
import { resetChatConditions } from '@/features/chat/conditions';
import { clearDraft, discardForeignDraft } from '@/stores/draft';
import { isLogoutPending, setLogoutPending } from '@/stores/logoutPending';
import { useSession } from '@/stores/session';

/**
 * 私人数据的 query key 一律带用户 id，换账号后旧账号的缓存不会被新账号读到；
 * 身份变化或会话失效时再整体移除（P0-01）。
 */
export const privateKeys = {
  me: (uid: number | null) => ['me', uid] as const,
  usage: (uid: number | null) => ['usage', uid] as const,
  conversations: (uid: number | null) => ['conversations', uid] as const,
  conversation: (uid: number | null, id: string | undefined) =>
    ['conversation', uid, id ?? null] as const,
};
const PRIVATE_ROOTS = ['me', 'usage', 'conversations', 'conversation'] as const;

export function removePrivateQueries(qc: QueryClient) {
  for (const k of PRIVATE_ROOTS) qc.removeQueries({ queryKey: [k] });
}

/**
 * 会话失效（SESSION_REVOKED、refresh 失败）：清 token 与私人缓存。
 * 草稿保留，同一账号重新登录后恢复；换了账号会被丢弃（见 stores/draft）。
 */
export function expireSession(qc: QueryClient) {
  useSession.getState().clear();
  removePrivateQueries(qc);
}

/** 主动退出（本 tab，或其他 tab 广播过来）：清 token、私人缓存、草稿与本次聊天条件，身份纪元 +1 */
export function signOutLocally(qc: QueryClient) {
  useSession.getState().signOut();
  removePrivateQueries(qc);
  clearDraft();
  resetChatConditions();
}

/**
 * 退出登录（技术栈 §4）：先请求后端吊销 Refresh 会话，再清本地并通知同源其他 tab。
 * 后端没收到（网络失败等）时本地照样清空，但留下 logout pending 标记：下次打开页面先补发退出，
 * 不会静默 refresh 回到登录态（P1-04）。返回 serverOk 供界面提示。
 */
export async function logout(qc: QueryClient): Promise<{ serverOk: boolean }> {
  let serverOk = true;
  try {
    await authApi.logout();
    setLogoutPending(false);
  } catch {
    serverOk = false;
    setLogoutPending(true);
  }
  signOutLocally(qc);
  broadcastLogout();
  return { serverOk };
}

/**
 * 登录 / 注册成功：用户已经重新确认身份，清掉“退出未送达”标记；
 * 新 token 只进内存，并通过同源频道交给其他 tab（避免它们各自 refresh 互相吊销）。
 */
export function adoptLogin(tok: TokenVO) {
  setLogoutPending(false);
  useSession.getState().setSession(tok.accessToken, tok.user);
  broadcastSession(tok);
}

/** 页面加载时补发上次没送达的退出；成功后清标记。返回是否仍未送达 */
export async function retryPendingLogout(): Promise<boolean> {
  if (!isLogoutPending()) return false;
  try {
    await authApi.logout();
    setLogoutPending(false);
    return false;
  } catch {
    return true;
  }
}

/**
 * 应用级会话协调：
 * - 其他 tab 拿到新 token（登录 / refresh）→ 本 tab 换用同一 token，避免各自轮换互相吊销；
 * - 其他 tab 退出 → 本 tab 一起退出；
 * - 身份纪元变化（退出或换账号）→ 清私人缓存、别人的草稿与聊天条件；
 * - 从已登录变为未登录 → 清私人缓存（已禁用的 query 仍会把缓存数据交给组件）。
 */
export function watchSession(qc: QueryClient): () => void {
  const stopChannel = listenAuthChannel((msg) => {
    if (msg.type === 'logout') {
      signOutLocally(qc);
      return;
    }
    const s = useSession.getState();
    if (s.accessToken === msg.accessToken || isLogoutPending()) return;
    s.setSession(msg.accessToken, msg.user);
  });
  const stopStore = useSession.subscribe((s, prev) => {
    if (s.epoch !== prev.epoch) {
      removePrivateQueries(qc);
      discardForeignDraft(s.user?.id ?? null);
      resetChatConditions();
    } else if (prev.status === 'authenticated' && s.status !== 'authenticated') {
      removePrivateQueries(qc);
    }
  });
  return () => {
    stopChannel();
    stopStore();
  };
}
