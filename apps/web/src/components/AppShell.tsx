import { useEffect, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink, useLocation } from 'react-router';
import { config } from '@/lib/env';
import { usePrefs } from '@/stores/prefs';
import { useSession } from '@/stores/session';
import { Icon } from './Icon';
import { ModeSwitch } from './ModeSwitch';
import { SydneySkyline } from './SydneySkyline';

/** 聊天、登录 / 注册 / 找回密码页不放底部线稿条（V-SYD-4） */
const NO_SKYLINE = [/^\/chat/, /^\/login/, /^\/register/, /^\/forgot-password/];

export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const modeNote = usePrefs((s) => s.modeNote);
  const clearModeNote = usePrefs((s) => s.clearModeNote);
  const user = useSession((s) => s.user);
  const showSkyline = !NO_SKYLINE.some((re) => re.test(pathname));

  // 换页面后清掉 mode 切换提示
  useEffect(() => {
    clearModeNote();
  }, [pathname, clearModeNote]);

  const tab = (
    to: string,
    icon: Parameters<typeof Icon>[0]['name'],
    label: string,
    match: RegExp,
  ) => (
    <Link
      to={to}
      className={match.test(pathname) ? 'on' : undefined}
      aria-current={match.test(pathname) ? 'page' : undefined}
    >
      <Icon name={icon} />
      {label}
    </Link>
  );

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        {t('app.skip')}
      </a>
      <header className="topbar">
        <Link className="logo" to="/" aria-label={t('app.homeLabel')}>
          <span className="logo-mark" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
          </span>
          <span>
            <span className="logo-text">{t('app.brand')}</span>
            <span className="logo-sub">{t('app.brandSub')}</span>
          </span>
        </Link>
        <ModeSwitch />
        <nav className="nav" aria-label={t('nav.main')}>
          <NavLink
            className={({ isActive }) => (isActive ? 'hide-phone on' : 'hide-phone')}
            to="/search"
          >
            <Icon name="search" />
            {t('nav.search')}
          </NavLink>
          <NavLink
            className={({ isActive }) => (isActive ? 'hide-phone on' : 'hide-phone')}
            to="/chat"
          >
            <Icon name="chat" />
            {t('nav.chat')}
          </NavLink>
          <Link className="acct" to="/account" aria-label={t('nav.account')}>
            {user ? user.email.slice(0, 1).toUpperCase() : <Icon name="user" />}
          </Link>
        </nav>
      </header>
      {config.mock && <div className="mock-note">{t('app.mockNote')}</div>}
      <div className="mode-note" role="status" aria-live="polite" hidden={!modeNote}>
        {modeNote}
      </div>
      <main id="main" className="app-main" tabIndex={-1}>
        {children}
      </main>
      {showSkyline && (
        <div className="sydney-strip">
          <SydneySkyline />
        </div>
      )}
      <footer className="foot">
        <span>{t('footer.disclaimer')}</span>
        <span>{t('footer.credit')}</span>
        <span>{t('footer.version')}</span>
      </footer>
      <nav className="tabbar" aria-label={t('nav.tabbar')}>
        {tab('/', 'home', t('nav.tabHome'), /^\/$/)}
        {tab('/search', 'search', t('nav.tabSearch'), /^\/(search|restaurants|menu-items)/)}
        {tab('/chat', 'chat', t('nav.tabChat'), /^\/chat/)}
        {tab(
          '/account',
          'user',
          t('nav.tabAccount'),
          /^\/(account|login|register|forgot-password)/,
        )}
      </nav>
    </div>
  );
}
