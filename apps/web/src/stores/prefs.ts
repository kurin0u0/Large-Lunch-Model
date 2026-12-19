import { create } from 'zustand';
import type { Mode } from '@/api/types';
import { DEFAULT_AGENT, isAgentKey, type AgentKey } from '@/features/persona/agents';

export type ThemePref = 'system' | 'light' | 'dark';

/** 只存本机、不上传的偏好（规范 §2.5 T-2、§3.5、G-3）。退出登录不清除。 */
export const STORAGE = {
  theme: 'llm-theme',
  agent: 'llm-agent',
  mode: 'llm-mode',
} as const;

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* 隐私模式下写入失败时只保留内存值 */
  }
}

function initialTheme(): ThemePref {
  const v = read(STORAGE.theme);
  return v === 'light' || v === 'dark' || v === 'system' ? v : 'system';
}

function initialAgent(): AgentKey {
  const v = read(STORAGE.agent);
  return v && isAgentKey(v) ? v : DEFAULT_AGENT;
}

function initialMode(): Mode {
  return read(STORAGE.mode) === 'DELIVERY' ? 'DELIVERY' : 'DINE_IN';
}

interface PrefsState {
  theme: ThemePref;
  agent: AgentKey;
  mode: Mode;
  /** 最近一次 mode 切换的提示文字，显示一行后由页面清掉 */
  modeNote: string | null;
  setTheme: (t: ThemePref) => void;
  setAgent: (a: AgentKey) => void;
  setMode: (m: Mode, note?: string) => void;
  clearModeNote: () => void;
}

export const usePrefs = create<PrefsState>((set) => ({
  theme: initialTheme(),
  agent: initialAgent(),
  mode: initialMode(),
  modeNote: null,
  setTheme: (theme) => {
    write(STORAGE.theme, theme);
    set({ theme });
  },
  setAgent: (agent) => {
    write(STORAGE.agent, agent);
    set({ agent });
  },
  setMode: (mode, note) => {
    write(STORAGE.mode, mode);
    set({ mode, modeNote: note ?? null });
  },
  clearModeNote: () => set({ modeNote: null }),
}));

/** 测试用：按当前 localStorage 重新初始化 */
export function resetPrefsFromStorage() {
  usePrefs.setState({
    theme: initialTheme(),
    agent: initialAgent(),
    mode: initialMode(),
    modeNote: null,
  });
}
