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
  /** 用户点击后重发本轮消息；用不用原幂等键由发送函数按请求快照决定（P1-07） */
  onResend: () => void;
  /** 停止进行中或待查的请求（以服务端返回的状态为准） */
  onStop: () => void;
  /** 只 GET 再查一次原请求 */
  onCheckAgain: () => void;
  /** 并发限制：现在就查一次用量 */
  onCheckConcurrency: () => void;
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
  onStop,
  onCheckAgain,
  onCheckConcurrency,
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
    case 'recovering':
      return aiBubble(
        <span>
          <span className="typing" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span className="delta" data-testid="recovering">
            {t('chat.recoveringText')}
          </span>
          {state.delta && <div className="delta">{state.delta}</div>}
        </span>,
      );
    case 'pending':
      return (
        <NoticeCard
          testId="pending-card"
          title={t('chat.card.pendingTitle')}
          actions={
            <>
              <button className="btn sm primary" type="button" onClick={onCheckAgain}>
                {t('chat.card.checkAgain')}
              </button>
              <button className="btn sm" type="button" onClick={onStop}>
                {t('chat.card.concStop')}
              </button>
            </>
          }
        >
          <p>{t('chat.card.pendingBody')}</p>
        </NoticeCard>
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
            <button className="btn sm" type="button" onClick={onResend}>
              {t('chat.card.resend')}
            </button>
          }
        >
          <p>{t('chat.card.cancelledBody')}</p>
        </NoticeCard>
      );
    case 'dataChanged': {
      // Java 的流内 error 只有错误码：没有具体门店时给真实可做的“去搜索”（P2-06）
      const store = state.result?.restaurantId;
      const dish = state.result?.dishName;
      return (
        <NoticeCard
          error
          testId="changed-card"
          title={t('chat.card.changedTitle')}
          actions={
            <>
              <button className="btn sm primary" type="button" onClick={onResend}>
                {t('chat.card.changedRetry')}
              </button>
              {store ? (
                <Link className="btn sm" to={`/restaurants/${encodeURIComponent(store)}`}>
                  {t('chat.card.changedStore')}
                </Link>
              ) : (
                <Link className="btn sm" to="/search">
                  {t('chat.card.goSearch')}
                </Link>
              )}
            </>
          }
        >
          <p>{dish ? t('chat.card.changedBody', { dish }) : t('chat.card.changedBodyUnknown')}</p>
        </NoticeCard>
      );
    }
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
            <button className="btn sm" type="button" onClick={onResend}>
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
      // 429 没有对方请求的 id，这里不能替用户停掉别处的请求；用 GET 查用量，结束后再让用户自己发
      return (
        <NoticeCard
          testId="concurrency-card"
          title={
            state.concurrencyCleared ? t('chat.card.concClearedTitle') : t('chat.card.concTitle')
          }
          actions={
            state.concurrencyCleared ? (
              <button className="btn sm primary" type="button" onClick={onResend}>
                {t('chat.card.resend')}
              </button>
            ) : (
              <button className="btn sm" type="button" onClick={onCheckConcurrency}>
                {t('chat.card.concCheck')}
              </button>
            )
          }
        >
          <p>
            {state.concurrencyCleared ? t('chat.card.concClearedBody') : t('chat.card.concBody')}
          </p>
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
            {state.blockedUntil
              ? t('chat.card.quotaBody', {
                  limit,
                  time: formatClock(new Date(state.blockedUntil).toISOString()),
                  tz,
                })
              : t('chat.card.quotaBodyUnknown', { limit })}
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
                <button className="btn sm" type="button" onClick={onResend}>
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
          case 'IDEMPOTENCY_CONFLICT':
            // 已重读会话；是否重发由用户决定，发送时会取最新版本、换新幂等键
            return (
              <button className="btn sm" type="button" onClick={onResend}>
                {t('chat.card.resend')}
              </button>
            );
          case 'BOT_VERIFICATION_UNAVAILABLE':
            return retry ? (
              <button className="btn sm" type="button" onClick={onResend}>
                {t('chat.card.later')}
              </button>
            ) : null;
          default:
            return retry ? (
              <button className="btn sm" type="button" onClick={onResend}>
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
