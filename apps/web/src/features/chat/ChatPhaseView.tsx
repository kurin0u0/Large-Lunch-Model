import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { formatClock } from '@/lib/time';
import { NoticeCard, ResultBlock } from './ChatCards';
import { showRetry, type ChatState } from './chatMachine';

interface Props {
  state: ChatState;
  agentName: string;
  conds: string;
  limit: number;
  tz: string;
  onEditConds: () => void;
  onKeep: () => void;
  /** reuseKey：admission 前失败的重试沿用原幂等键 */
  onResend: (reuseKey: boolean) => void;
  onStopActive: () => void;
  onFocusInput: () => void;
}

/** “其他错误”文案（规范 §6.1 表二） */
function otherErrorText(code: string | null, t: (k: string) => string): string {
  switch (code) {
    case 'EMAIL_VERIFICATION_REQUIRED':
      return t('chat.card.emailVerify');
    case 'ACCOUNT_DISABLED':
      return t('chat.card.accountDisabled');
    case 'SESSION_REVOKED':
      return t('chat.card.sessionRevoked');
    case 'SESSION_REFRESHED':
      return t('chat.card.sessionRefreshed');
    case 'CONVERSATION_BUSY':
    case 'VERSION_CONFLICT':
      return t('chat.card.conversationBusy');
    case 'IDEMPOTENCY_CONFLICT':
      return t('chat.card.idempotency');
    case 'PROVIDER_TIMEOUT':
    case 'INVALID_MODEL_OUTPUT':
      return t('chat.card.unreliable');
    case 'BOT_VERIFICATION_UNAVAILABLE':
      return t('chat.card.botUnavailable');
    case 'NETWORK_ERROR':
      return t('chat.card.network');
    default:
      return t('chat.card.generic');
  }
}

/** 本轮的消息区呈现（规范 §6.1 “消息区呈现 / 可用操作”两列） */
export function ChatPhaseView({
  state,
  agentName,
  conds,
  limit,
  tz,
  onEditConds,
  onKeep,
  onResend,
  onStopActive,
  onFocusInput,
}: Props) {
  const { t } = useTranslation();
  const retry = showRetry(state);
  const aiBubble = (body: React.ReactNode) => (
    <div className="msg ai">
      <div className="by">{agentName}</div>
      {body}
    </div>
  );

  switch (state.phase) {
    case 'idle':
      return null;
    case 'thinking':
      return aiBubble(
        <span role="status">
          <span className="typing" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span className="delta">{t('chat.thinkingText')}</span>
        </span>,
      );
    case 'speaking':
      return aiBubble(
        <>
          <span className="delta" data-testid="delta">
            {state.delta}
          </span>
          <div className="src">{t('chat.deltaNote')}</div>
        </>,
      );
    case 'result':
      return (
        <>
          {state.delta &&
            aiBubble(
              <>
                <span className="delta">{state.delta}</span>
                <div className="src">{t('chat.aiCardNote')}</div>
              </>,
            )}
          {state.result && <ResultBlock r={state.result} />}
        </>
      );
    case 'confirm':
      return (
        <NoticeCard
          testId="confirm-card"
          title={t('chat.card.confirmTitle')}
          actions={
            <>
              <button className="btn sm primary" type="button" onClick={onEditConds}>
                {t('chat.card.confirmGo')}
              </button>
              <button className="btn sm" type="button" onClick={onKeep}>
                {t('chat.card.confirmKeep')}
              </button>
            </>
          }
        >
          <p>{t('chat.card.confirmBody', { hint: state.confirmHint })}</p>
        </NoticeCard>
      );
    case 'noCandidates':
      return (
        <NoticeCard
          testId="empty-card"
          title={t('chat.card.noCandTitle')}
          actions={
            <button className="btn sm" type="button" onClick={onEditConds}>
              {t('chat.card.editConds')}
            </button>
          }
        >
          <p>{t('chat.card.noCandBody', { conds })}</p>
        </NoticeCard>
      );
    case 'strict':
      // 严格空结果：不得提供“切到普通模式”按钮
      return (
        <NoticeCard
          testId="strict-card"
          title={t('chat.card.strictTitle')}
          actions={
            <button className="btn sm" type="button" onClick={onEditConds}>
              {t('chat.card.editConds')}
            </button>
          }
        >
          <p>{t('chat.card.strictBody')}</p>
        </NoticeCard>
      );
    case 'cancelled':
      return (
        <NoticeCard
          testId="cancelled-card"
          title={t('chat.card.cancelledTitle')}
          actions={
            <button className="btn sm" type="button" onClick={() => onResend(false)}>
              {t('chat.card.resend')}
            </button>
          }
        >
          <p>{t('chat.card.cancelledBody')}</p>
        </NoticeCard>
      );
    case 'dataChanged':
      return (
        <NoticeCard
          error
          testId="changed-card"
          title={t('chat.card.changedTitle')}
          actions={
            <>
              <button className="btn sm primary" type="button" onClick={() => onResend(false)}>
                {t('chat.card.changedRetry')}
              </button>
              <Link
                className="btn sm"
                to={
                  state.result?.restaurantId
                    ? `/restaurants/${state.result.restaurantId}`
                    : '/search'
                }
              >
                {t('chat.card.changedStore')}
              </Link>
            </>
          }
        >
          <p>{t('chat.card.changedBody', { dish: state.result?.dishName ?? '所选的菜' })}</p>
        </NoticeCard>
      );
    case 'authRequired':
      return (
        <NoticeCard
          testId="login-card"
          title={t('chat.card.loginTitle')}
          actions={
            <>
              <Link className="btn sm primary" to="/login" state={{ from: '/chat' }}>
                {t('chat.card.login')}
              </Link>
              <Link className="btn sm" to="/register">
                {t('chat.card.register')}
              </Link>
              <Link className="btn sm ghost" to="/search">
                {t('chat.card.browse')}
              </Link>
            </>
          }
        >
          <p>{t('chat.card.loginBody')}</p>
        </NoticeCard>
      );
    case 'verify':
      return null; // Turnstile 内联显示在输入框上方
    case 'challengeFailed':
      return (
        <NoticeCard
          error
          testId="challenge-card"
          title={t('chat.card.challengeTitle')}
          actions={
            <button className="btn sm" type="button" onClick={() => onResend(true)}>
              {t('chat.card.reverify')}
            </button>
          }
        >
          <p>{t('chat.card.challengeBody')}</p>
        </NoticeCard>
      );
    case 'tooLong':
      return (
        <NoticeCard
          error
          testId="toolong-card"
          title={t('chat.card.tooLongTitle')}
          actions={
            <button className="btn sm" type="button" onClick={onFocusInput}>
              {t('chat.card.tooLongAct')}
            </button>
          }
        >
          <p>{t('chat.card.tooLongBody')}</p>
        </NoticeCard>
      );
    case 'rateLimited':
      return (
        <NoticeCard error testId="rate-card" title={t('chat.card.rateTitle')}>
          <p>{t('chat.card.rateBody')}</p>
        </NoticeCard>
      );
    case 'concurrency':
      return (
        <NoticeCard
          testId="concurrency-card"
          title={t('chat.card.concTitle')}
          actions={
            <>
              <Link className="btn sm" to="/account">
                {t('chat.card.concView')}
              </Link>
              {state.requestId && (
                <button className="btn sm" type="button" onClick={onStopActive}>
                  {t('chat.card.concStop')}
                </button>
              )}
            </>
          }
        >
          <p>{t('chat.card.concBody')}</p>
        </NoticeCard>
      );
    case 'quota':
      return (
        <NoticeCard
          error
          testId="quota-card"
          title={t('chat.card.quotaTitle')}
          actions={
            <Link className="btn sm" to="/search">
              {t('chat.card.goSearch')}
            </Link>
          }
        >
          <p>
            {t('chat.card.quotaBody', {
              limit,
              time: state.blockedUntil
                ? formatClock(new Date(state.blockedUntil).toISOString())
                : t('common.unknown'),
              tz,
            })}
          </p>
        </NoticeCard>
      );
    case 'busy':
      return (
        <NoticeCard
          error
          testId="busy-card"
          title={t('chat.card.busyTitle')}
          actions={
            <>
              {retry && (
                <button className="btn sm" type="button" onClick={() => onResend(true)}>
                  {t('chat.card.later')}
                </button>
              )}
              <Link className="btn sm" to="/search">
                {t('chat.card.goSearch')}
              </Link>
            </>
          }
        >
          <p>{t('chat.card.busyBody')}</p>
        </NoticeCard>
      );
    case 'error': {
      const code = state.errorCode;
      const actions = (() => {
        switch (code) {
          case 'EMAIL_VERIFICATION_REQUIRED':
            return (
              <Link className="btn sm primary" to="/account">
                {t('chat.card.emailVerifyAct')}
              </Link>
            );
          case 'ACCOUNT_DISABLED':
            return (
              <Link className="btn sm" to="/search">
                {t('chat.card.goSearch')}
              </Link>
            );
          case 'SESSION_REVOKED':
            return (
              <Link className="btn sm primary" to="/login" state={{ from: '/chat' }}>
                {t('chat.card.login')}
              </Link>
            );
          case 'CONVERSATION_BUSY':
          case 'VERSION_CONFLICT':
            return null; // 已自动重读会话，不自动重发
          case 'IDEMPOTENCY_CONFLICT':
            return (
              <button className="btn sm" type="button" onClick={() => onResend(false)}>
                {t('chat.card.resend')}
              </button>
            );
          case 'BOT_VERIFICATION_UNAVAILABLE':
            return retry ? (
              <button className="btn sm" type="button" onClick={() => onResend(true)}>
                {t('chat.card.later')}
              </button>
            ) : null;
          default:
            return retry ? (
              <button className="btn sm" type="button" onClick={() => onResend(false)}>
                {t('common.retry')}
              </button>
            ) : null;
        }
      })();
      return (
        <NoticeCard error testId="error-card" title={t('chat.card.errorTitle')} actions={actions}>
          <p data-code={code ?? undefined}>{otherErrorText(code, t)}</p>
        </NoticeCard>
      );
    }
    default:
      return null;
  }
}
