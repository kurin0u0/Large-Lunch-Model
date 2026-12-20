import { create } from 'zustand';
import type { AllergenMode, ChatConditions } from '@/api/types';
import { usePrefs } from '@/stores/prefs';

/**
 * 聊天“本次条件”（规范 §5.5）：由用户在对话框里确认，AI 不会从聊天里改条件。
 * mode 与全局堂食 / 外卖切换保持一致（G-3），其余条件只存当前 tab。
 * 默认不预选任何忌口（原型里的“不含花生”只是演示值，P2-4）。
 */
const KEY = 'llm-chat-conditions';

interface Local {
  area: string | null;
  budget: string;
  allergens: string[];
  excludeProteins: string[];
  allergenMode: AllergenMode;
}

const DEFAULT: Local = {
  area: 'sydney_kingsford',
  budget: '18.00',
  allergens: [],
  excludeProteins: [],
  allergenMode: 'EXCLUDE_PRESENT',
};

const strings = (v: unknown): string[] | null =>
  Array.isArray(v) && v.every((x) => typeof x === 'string') ? (v as string[]) : null;

function load(): Local {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return DEFAULT;
    const v = JSON.parse(raw) as Partial<Record<keyof Local, unknown>>;
    return {
      area: typeof v.area === 'string' || v.area === null ? v.area : DEFAULT.area,
      budget: typeof v.budget === 'string' ? v.budget : DEFAULT.budget,
      allergens: strings(v.allergens) ?? DEFAULT.allergens,
      excludeProteins: strings(v.excludeProteins) ?? DEFAULT.excludeProteins,
      allergenMode: v.allergenMode === 'STRICT' ? 'STRICT' : 'EXCLUDE_PRESENT',
    };
  } catch {
    return DEFAULT;
  }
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
  const { area, budget, allergens, excludeProteins, allergenMode, set } = useChatConditionStore();
  const value: ChatConditions = { mode, area, budget, allergens, excludeProteins, allergenMode };
  const update = (c: ChatConditions) => {
    if (c.mode !== mode) setMode(c.mode);
    set({
      area: c.area,
      budget: c.budget,
      allergens: c.allergens,
      excludeProteins: c.excludeProteins,
      allergenMode: c.allergenMode,
    });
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
