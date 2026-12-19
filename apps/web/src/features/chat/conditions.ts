import { create } from 'zustand';
import type { AllergenMode, ChatConditions } from '@/api/types';
import { usePrefs } from '@/stores/prefs';

/**
 * 聊天“本次条件”（规范 §5.5）：由用户在对话框里确认，AI 不会从聊天里改条件。
 * mode 与全局堂食 / 外卖切换保持一致（G-3），其余条件只存当前 tab。
 */
const KEY = 'llm-chat-conditions';

interface Local {
  area: string | null;
  budget: string;
  allergens: string[];
  allergenMode: AllergenMode;
}

const DEFAULT: Local = {
  area: 'sydney_kingsford',
  budget: '18.00',
  allergens: ['peanut'],
  allergenMode: 'EXCLUDE_PRESENT',
};

function load(): Local {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (raw) return { ...DEFAULT, ...(JSON.parse(raw) as Partial<Local>) };
  } catch {
    /* ignore */
  }
  return DEFAULT;
}

interface State extends Local {
  set: (c: Local) => void;
}

export const useChatConditionStore = create<State>((set) => ({
  ...load(),
  set: (c) => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(c));
    } catch {
      /* ignore */
    }
    set(c);
  },
}));

export function useChatConditions(): [ChatConditions, (c: ChatConditions) => void] {
  const mode = usePrefs((s) => s.mode);
  const setMode = usePrefs((s) => s.setMode);
  const { area, budget, allergens, allergenMode, set } = useChatConditionStore();
  const value: ChatConditions = { mode, area, budget, allergens, allergenMode };
  const update = (c: ChatConditions) => {
    if (c.mode !== mode) setMode(c.mode);
    set({ area: c.area, budget: c.budget, allergens: c.allergens, allergenMode: c.allergenMode });
  };
  return [value, update];
}

export function resetChatConditions() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
  useChatConditionStore.setState({ ...DEFAULT });
}
