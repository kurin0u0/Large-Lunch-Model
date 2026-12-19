import type { QueryClient } from '@tanstack/react-query';
import { authApi } from '@/api/account';
import { clearDraft } from '@/stores/draft';
import { useSession } from '@/stores/session';

/** 私人数据的 query key 前缀，退出时整体清掉 */
export const PRIVATE_KEYS = ['me', 'usage', 'conversations', 'conversation'] as const;

const CHANNEL = 'llm-auth';

export function clearPrivateState(qc: QueryClient) {
  useSession.getState().clear();
  for (const k of PRIVATE_KEYS) qc.removeQueries({ queryKey: [k] });
  clearDraft();
}

/** 退出登录：调用后端、清内存 token / 私人缓存 / 草稿，并通知同源其他 tab（技术栈 §4）。 */
export async function logout(qc: QueryClient) {
  try {
    await authApi.logout();
  } catch {
    /* 后端重复退出也算成功；网络失败时本地仍然清掉 */
  }
  clearPrivateState(qc);
  try {
    const ch = new BroadcastChannel(CHANNEL);
    ch.postMessage({ type: 'logout' });
    ch.close();
  } catch {
    /* 不支持 BroadcastChannel 的环境 */
  }
}

/** 监听其他 tab 的退出广播 */
export function listenLogout(qc: QueryClient): () => void {
  if (typeof BroadcastChannel === 'undefined') return () => {};
  const ch = new BroadcastChannel(CHANNEL);
  ch.onmessage = (e: MessageEvent<{ type?: string }>) => {
    if (e.data?.type === 'logout') clearPrivateState(qc);
  };
  return () => ch.close();
}
