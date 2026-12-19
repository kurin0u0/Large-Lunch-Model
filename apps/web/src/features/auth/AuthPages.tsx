import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';
import { authApi, type CodePurpose } from '@/api/account';
import { SydneySkyline } from '@/components/SydneySkyline';
import { Mascot } from '@/features/persona/Mascot';
import { maskEmail } from '@/lib/text';
import { useCountdown } from '@/lib/useCountdown';
import { loadDraft } from '@/stores/draft';
import { usePrefs } from '@/stores/prefs';
import { useSession } from '@/stores/session';
import { authErrorView, EMAIL_RE, passwordOk, type AuthErrorView } from './authErrors';
import { OtpInput, type OtpHandle } from './OtpInput';
import { clearPrivateState } from './sessionActions';
import { useTurnstile } from './useTurnstile';

/** 登录 / 注册 / 找回密码共用布局：桌面左侧看板娘插图，手机隐藏（规范 §5.6） */
function AuthLayout({ bubble, children }: { bubble: string; children: ReactNode }) {
  const agent = usePrefs((s) => s.agent);
  return (
    <div className="auth">
      <div className="art tone" aria-hidden="true">
        <SydneySkyline mini />
        <Mascot agent={agent} kind="full" />
        <p className="bubble">{bubble}</p>
      </div>
      {children}
    </div>
  );
}

function Banner({ view, extra }: { view: AuthErrorView | null; extra?: ReactNode }) {
  const left = useCountdown(view?.retryUntil ?? null);
  if (!view?.banner) return null;
  return (
    <div className="banner err" role="alert">
      {view.banner}
      {view.retryAfter != null && left > 0 && <span className="num"> （{left}s）</span>}
      {extra}
    </div>
  );
}

/** 登录后去哪：有未发送草稿回聊天（不自动发送），否则回来源页 */
function useAfterLogin() {
  const navigate = useNavigate();
  const location = useLocation();
  return () => {
    const from = (location.state as { from?: string } | null)?.from;
    if (loadDraft()) navigate('/chat', { replace: true, state: { draftRestored: true } });
    else navigate(from ?? '/', { replace: true });
  };
}

export function LoginPage() {
  const { t } = useTranslation();
  const setSession = useSession((s) => s.setSession);
  const after = useAfterLogin();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<AuthErrorView | null>(null);
  const [needBot, setNeedBot] = useState(false);
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState(false);
  const ts = useTurnstile('auth_login', true);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!EMAIL_RE.test(email.trim()) || !password) return;
    setBusy(true);
    setError(null);
    try {
      const tok = await authApi.login({
        email: email.trim(),
        password,
        turnstileToken: needBot ? (ts.consume() ?? undefined) : undefined,
      });
      setSession(tok.accessToken, tok.user);
      after();
    } catch (err) {
      const v = authErrorView(err, 'login');
      setError(v);
      if (v.code === 'BOT_VERIFICATION_FAILED' || v.code === 'AUTH_RATE_LIMITED') setNeedBot(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthLayout bubble={t('persona.loginBubble')}>
      <form onSubmit={submit} noValidate aria-labelledby="login-title">
        <h1 id="login-title" className="h-serif">
          {t('auth.loginTitle')}
        </h1>
        <Banner view={error} />
        <div className="field">
          <label htmlFor="login-email">{t('auth.email')}</label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={touched && !EMAIL_RE.test(email.trim()) ? true : undefined}
          />
          {touched && !EMAIL_RE.test(email.trim()) && (
            <div className="err-text">{t('auth.invalidEmail')}</div>
          )}
        </div>
        <div className="field">
          <label htmlFor="login-password">{t('auth.password')}</label>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {touched && !password && <div className="err-text">{t('auth.required')}</div>}
        </div>
        {needBot && (
          <>
            <p className="src" style={{ margin: 0 }}>
              {t('auth.turnstileNeeded')}
            </p>
            {ts.element}
          </>
        )}
        <button className="btn primary" type="submit" disabled={busy || (needBot && !ts.ready)}>
          {t('auth.login')}
        </button>
        <p className="src" style={{ margin: 0 }}>
          <Link to="/forgot-password">{t('auth.forgot')}</Link> · {t('auth.noAccount')}
          <Link to="/register">{t('auth.register')}</Link>
        </p>
        <p className="src" style={{ margin: 0 }}>
          {t('auth.loginDraftNote')}
        </p>
      </form>
    </AuthLayout>
  );
}

/* ---------------- 注册 / 找回密码：邮箱 → 验证码 → 密码 ---------------- */

function Steps({ step, last }: { step: 1 | 2 | 3; last: string }) {
  const { t } = useTranslation();
  const labels = [t('auth.step1'), t('auth.step2'), last];
  return (
    <ol className="steps" aria-label={t('auth.steps')}>
      {labels.map((l, i) => (
        <li key={l} aria-current={step === i + 1 ? 'step' : undefined}>
          {l}
        </li>
      ))}
    </ol>
  );
}

function EmailCodeFlow({
  purpose,
}: {
  purpose: Extract<CodePurpose, 'REGISTER' | 'RESET_PASSWORD'>;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const setSession = useSession((s) => s.setSession);
  const after = useAfterLogin();
  const register = purpose === 'REGISTER';
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<AuthErrorView | null>(null);
  const [resendAt, setResendAt] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [touched, setTouched] = useState(false);
  const [done, setDone] = useState(false);
  const otp = useRef<OtpHandle>(null);
  const codeLabel = useId();
  const codeErr = useId();
  const resendLeft = useCountdown(resendAt);
  const codeTs = useTurnstile('auth_email_code');
  const submitTs = useTurnstile(register ? 'auth_register' : 'auth_password_reset');

  useEffect(() => {
    if (step === 2) otp.current?.focusFirst();
  }, [step]);

  const sendCode = async () => {
    setTouched(true);
    if (!EMAIL_RE.test(email.trim())) return;
    const token = codeTs.consume();
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      await authApi.sendCode(email.trim(), purpose, token);
      setStep(2);
      setResendAt(Date.now() + 60_000);
      setCode('');
    } catch (err) {
      setError(authErrorView(err, 'code'));
    } finally {
      setBusy(false);
    }
  };

  const toPassword = (e: FormEvent) => {
    e.preventDefault();
    if (code.length !== 6) {
      setError({ code: 'LOCAL', banner: null, field: 'code', inline: t('auth.codeIncomplete') });
      return;
    }
    setError(null);
    setStep(3);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!passwordOk(password)) return;
    const token = submitTs.consume();
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      if (register) {
        const tok = await authApi.register({
          email: email.trim(),
          password,
          code,
          turnstileToken: token,
        });
        setSession(tok.accessToken, tok.user);
        after();
      } else {
        await authApi.resetPassword({ email: email.trim(), password, code, turnstileToken: token });
        // 重设后所有设备的登录都失效，本地也一并清掉
        clearPrivateState(qc);
        setDone(true);
      }
    } catch (err) {
      const v = authErrorView(err, 'submit');
      setError(v);
      if (v.field === 'code') {
        setCode('');
        setStep(2);
      }
    } finally {
      setBusy(false);
    }
  };

  const title = register ? t('auth.registerTitle') : t('auth.forgotTitle');
  const titleId = `${purpose}-title`;

  if (done) {
    return (
      <form aria-labelledby={titleId} onSubmit={(e) => e.preventDefault()}>
        <h1 id={titleId} className="h-serif">
          {title}
        </h1>
        <div className="banner" role="status">
          {t('auth.resetDone')}
        </div>
        <Link className="btn primary" to="/login">
          {t('auth.toLogin')}
        </Link>
      </form>
    );
  }

  const registeredExtra =
    error?.code === 'EMAIL_ALREADY_REGISTERED' ? (
      <>
        {' '}
        <Link to="/login">{t('auth.toLogin')}</Link> ·{' '}
        <Link to="/forgot-password">{t('auth.forgot')}</Link>
      </>
    ) : null;

  return (
    <form
      aria-labelledby={titleId}
      noValidate
      onSubmit={
        step === 1 ? (e) => (e.preventDefault(), void sendCode()) : step === 2 ? toPassword : submit
      }
    >
      <Steps step={step} last={register ? t('auth.step3Register') : t('auth.step3Reset')} />
      <h1 id={titleId} className="h-serif">
        {title}
      </h1>
      <Banner view={error} extra={registeredExtra} />
      {step === 1 && (
        <>
          <div className="field">
            <label htmlFor={`${purpose}-email`}>{t('auth.email')}</label>
            <input
              id={`${purpose}-email`}
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={touched && !EMAIL_RE.test(email.trim()) ? true : undefined}
            />
            {touched && !EMAIL_RE.test(email.trim()) && (
              <div className="err-text">{t('auth.invalidEmail')}</div>
            )}
          </div>
          {codeTs.element}
          <button className="btn primary" type="submit" disabled={busy || !codeTs.ready}>
            {t('auth.sendCode')}
          </button>
        </>
      )}
      {step === 2 && (
        <>
          <p className="muted" style={{ margin: 0 }}>
            {t('auth.codeSent', { email: maskEmail(email.trim()) })}
          </p>
          <div className="field">
            <span className="label" id={codeLabel}>
              {t('auth.codeLabel')}
            </span>
            <OtpInput
              ref={otp}
              value={code}
              onChange={setCode}
              labelId={codeLabel}
              invalid={error?.field === 'code'}
              describedBy={error?.field === 'code' ? codeErr : undefined}
            />
            {error?.field === 'code' && (
              <div className="err-text" id={codeErr} role="alert">
                {error.inline}
              </div>
            )}
          </div>
          <div className="kv" style={{ fontSize: 14 }}>
            {resendLeft > 0 ? (
              <span className="muted num">{t('auth.resendIn', { seconds: resendLeft })}</span>
            ) : (
              <button
                className="btn sm ghost"
                type="button"
                disabled={busy || !codeTs.ready}
                onClick={() => void sendCode()}
              >
                {t('auth.resend')}
              </button>
            )}
            <button className="btn sm ghost" type="button" onClick={() => setStep(1)}>
              {t('auth.changeEmail')}
            </button>
          </div>
          {codeTs.element}
          <button className="btn primary" type="submit">
            {t('auth.next')}
          </button>
        </>
      )}
      {step === 3 && (
        <>
          <div className="field">
            <label htmlFor={`${purpose}-pw`}>
              {register ? t('auth.password') : t('auth.newPassword')}
            </label>
            <input
              id={`${purpose}-pw`}
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={
                (touched && !passwordOk(password)) || error?.field === 'password' ? true : undefined
              }
              aria-describedby={`${purpose}-pw-rule`}
            />
            <div
              id={`${purpose}-pw-rule`}
              className={
                (touched && !passwordOk(password)) || error?.field === 'password'
                  ? 'err-text'
                  : 'src'
              }
            >
              {error?.field === 'password' ? error.inline : t('auth.passwordRule')}
            </div>
          </div>
          {submitTs.element}
          <button className="btn primary" type="submit" disabled={busy || !submitTs.ready}>
            {register ? t('auth.finishRegister') : t('auth.resetSubmit')}
          </button>
          {!register && (
            <p className="src" style={{ margin: 0 }}>
              {t('auth.resetNote')}
            </p>
          )}
        </>
      )}
      <p className="src" style={{ margin: 0 }}>
        {t('auth.hasAccount')}
        <Link to="/login">{t('auth.login')}</Link>
        {register && (
          <>
            {' · '}
            <Link to="/forgot-password">{t('auth.forgot')}</Link>
          </>
        )}
      </p>
    </form>
  );
}

export function RegisterPage() {
  const { t } = useTranslation();
  return (
    <AuthLayout bubble={t('persona.registerBubble')}>
      <EmailCodeFlow purpose="REGISTER" />
    </AuthLayout>
  );
}

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  return (
    <AuthLayout bubble={t('persona.forgotBubble')}>
      <EmailCodeFlow purpose="RESET_PASSWORD" />
    </AuthLayout>
  );
}
