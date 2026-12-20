/**
 * 服务端退出没有送达（网络失败）时留一个标记：HttpOnly Refresh Cookie 可能仍然有效，
 * 下次打开页面时不能静默 refresh 回到登录态，而是先再发一次退出。
 * 标记只是 "1"，不含任何凭证；用户主动重新登录时清除。
 */
const KEY = 'llm-logout-pending';

export function isLogoutPending(): boolean {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

export function setLogoutPending(pending: boolean) {
  try {
    if (pending) localStorage.setItem(KEY, '1');
    else localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
