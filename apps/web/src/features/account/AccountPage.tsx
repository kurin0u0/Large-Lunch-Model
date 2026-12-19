import { useId, useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { authApi } from '@/api/account';
import { isApiError } from '@/api/errors';
import { authErrorView } from '@/features/auth/authErrors';
import { OtpInput } from '@/features/auth/OtpInput';
import { logout } from '@/features/auth/sessionActions';
import { useTurnstile } from '@/features/auth/useTurnstile';
import { AgentPicker } from '@/features/persona/AgentPicker';
import { formatClock, timeZoneLabel } from '@/lib/time';
import { usePrefs, type ThemePref } from '@/stores/prefs';
import { useSession } from '@/stores/session';

function ThemeSeg({ labelledBy }: { labelledBy: string }) {
  const { t } = useTranslation();
  const theme = usePrefs((s) => s.theme);
  const setTheme = usePrefs((s) => s.setTheme);
  const name = useId();
  const opts: [ThemePref, string][] = [
    ['system', t('account.themeSystem')],
    ['light', t('account.themeLight')],
    ['dark', t('account.themeDark')],
  ];
  return (
    <span className="theme-seg" role="radiogroup" aria-labelledby={labelledBy}>
      {opts.map(([v, label]) => (
        <label key={v}>
          <input
            type="radio"
            name={name}
            value={v}
            checked={theme === v}
            onChange={() => setTheme(v)}
          />
          <span>{label}</span>
        </label>
      ))}
    </span>
  );
}

function VerifyEmail() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const user = useSession((s) => s.user);
  const setUser = useSession((s) => s.setUser);
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const ts = useTurnstile('auth_email_code');
  const labelId = useId();
  if (!user || user.emailVerified) return null;
  const send = async () => {
    const tk = ts.consume();
    if (!tk) return;
    try {
      await authApi.sendCode(user.email, 'VERIFY_EMAIL', tk);
      setSent(true);
      setMsg(null);
    } catch (e) {
      setMsg(authErrorView(e, 'code').banner);
    }
  };
  const verify = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await authApi.verifyEmail(code);
      setUser({ ...user, emailVerified: true });
      await qc.invalidateQueries({ queryKey: ['me'] });
      setMsg(t('account.verifyDone'));
    } catch (err) {
      setMsg(authErrorView(err, 'submit').inline ?? authErrorView(err, 'submit').banner);
    }
  };
  return (
    <form
      className="card"
      style={{ padding: 18, display: 'grid', gap: 10, marginTop: 14 }}
      onSubmit={verify}
    >
      <h2 style={{ margin: 0, fontSize: 18 }}>{t('account.verifyTitle')}</h2>
      {msg && (
        <div className="banner" role="status">
          {msg}
        </div>
      )}
      {ts.element}
      <button className="btn sm" type="button" onClick={() => void send()} disabled={!ts.ready}>
        {t('account.verifySend')}
      </button>
      {sent && (
        <>
          <span className="label" id={labelId}>
            {t('auth.codeLabel')}
          </span>
          <OtpInput value={code} onChange={setCode} labelId={labelId} />
          <button className="btn sm primary" type="submit" disabled={code.length !== 6}>
            {t('account.verifySubmit')}
          </button>
        </>
      )}
    </form>
  );
}

/** 我的（规范 §5.7） */
export function AccountPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const status = useSession((s) => s.status);
  const user = useSession((s) => s.user);
  const authed = status === 'authenticated';
  const usage = useQuery({ queryKey: ['usage'], queryFn: authApi.usage, enabled: authed });
  const agentId = useId();
  const themeId = useId();

  const doLogout = async () => {
    await logout(qc);
    navigate('/', { replace: true });
  };

  const prefs = (
    <>
      <div className="kv">
        <span className="muted" id={agentId}>
          {t('account.myAgent')}
        </span>
        <AgentPicker labelledBy={agentId} />
      </div>
      <div className="kv">
        <span className="muted" id={themeId}>
          {t('account.appearance')}
        </span>
        <ThemeSeg labelledBy={themeId} />
      </div>
    </>
  );

  const u = usage.data;
  const tz = timeZoneLabel();
  return (
    <div className="wrap" style={{ maxWidth: 760 }}>
      <h1 className="h-serif" style={{ margin: '0 0 16px', fontSize: 30 }}>
        {t('account.title')}
      </h1>
      {!authed && status !== 'unknown' && (
        <div className="notice" style={{ marginBottom: 16 }}>
          <div>
            <h2 style={{ margin: '0 0 4px', fontSize: 16 }}>{t('account.guestTitle')}</h2>
            <p>{t('account.guestBody')}</p>
            <div className="acts">
              <Link className="btn sm primary" to="/login" state={{ from: '/account' }}>
                {t('auth.login')}
              </Link>
              <Link className="btn sm" to="/register">
                {t('auth.register')}
              </Link>
            </div>
          </div>
        </div>
      )}
      <div className="card" style={{ padding: 18, display: 'grid', gap: 14 }}>
        {authed && user && (
          <>
            <div className="kv">
              <span className="muted">{t('account.email')}</span>
              <span>
                {user.email}{' '}
                {user.emailVerified ? (
                  <span className="st ok">{t('account.verified')}</span>
                ) : (
                  <span className="st unk">{t('account.unverified')}</span>
                )}
              </span>
            </div>
            <div className="kv">
              <span className="muted">{t('account.usage')}</span>
              <span className="num" data-testid="usage">
                {u ? (
                  <b>
                    {t('account.usageValue', {
                      used: u.requests,
                      limit: u.limit,
                      time: formatClock(u.reset_at),
                      tz,
                    })}
                  </b>
                ) : usage.isError && isApiError(usage.error) ? (
                  t('common.unknown')
                ) : (
                  '…'
                )}
              </span>
            </div>
            {u && (
              <div
                className="meter"
                role="progressbar"
                aria-label={t('account.usage')}
                aria-valuemin={0}
                aria-valuemax={u.limit}
                aria-valuenow={u.requests}
              >
                <i
                  style={{ width: `${Math.min(100, (u.requests / Math.max(1, u.limit)) * 100)}%` }}
                />
              </div>
            )}
            <div className="kv">
              <span className="muted">{t('account.active')}</span>
              <span className="num">
                {u ? t('account.activeValue', { active: u.active }) : '…'}
              </span>
            </div>
            <div className="kv">
              <span className="muted">{t('account.retention')}</span>
              <span>{t('account.retentionValue')}</span>
            </div>
          </>
        )}
        {prefs}
      </div>
      <VerifyEmail />
      <p className="src">{t('account.localNote')}</p>
      <p className="src credit">{t('account.credit')}</p>
      {authed && (
        <>
          <div className="row-wrap" style={{ gap: 12, marginTop: 18 }}>
            <Link className="btn" to="/forgot-password">
              {t('account.changePassword')}
            </Link>
            <button className="btn" type="button" onClick={() => void doLogout()}>
              {t('account.logout')}
            </button>
          </div>
          <p className="src">{t('account.logoutNote')}</p>
        </>
      )}
    </div>
  );
}
