import { useEffect, useState } from 'react';
import { usePrefs, type ThemePref } from '@/stores/prefs';

export type ResolvedTheme = 'light' | 'dark';

function systemDark(): boolean {
  return (
    typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-color-scheme: dark)').matches
  );
}

export function resolveTheme(pref: ThemePref, sysDark = systemDark()): ResolvedTheme {
  if (pref === 'system') return sysDark ? 'dark' : 'light';
  return pref;
}

/** 把主题写到 <html data-theme> 与 color-scheme；system 时实时跟随系统（规范 §2.5 T-1/T-3）。 */
export function useThemeSync(): ResolvedTheme {
  const pref = usePrefs((s) => s.theme);
  const [sysDark, setSysDark] = useState(systemDark);

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)');
    if (!mq) return;
    const on = (e: MediaQueryListEvent) => setSysDark(e.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);

  const resolved = resolveTheme(pref, sysDark);
  useEffect(() => {
    const root = document.documentElement;
    root.setAttribute('data-theme', resolved);
    root.style.colorScheme = resolved;
  }, [resolved]);
  return resolved;
}
