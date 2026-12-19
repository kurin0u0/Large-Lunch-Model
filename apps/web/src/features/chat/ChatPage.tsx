import {
  useCallback,
  useEffect,
  useReducer,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { authApi } from '@/api/account';
import { conversationApi, streamRecommendation, type StreamEvent } from '@/api/chat';
import { isApiError, NETWORK_ERROR } from '@/api/errors';
import type { ConversationTurn } from '@/api/types';
import { SydneySkyline } from '@/components/SydneySkyline';
import { refreshSession } from '@/api/http';
import { clearPrivateState } from '@/features/auth/sessionActions';
import { useTurnstile } from '@/features/auth/useTurnstile';
import { AgentPicker } from '@/features/persona/AgentPicker';
import { Mascot } from '@/features/persona/Mascot';
import { uuid } from '@/lib/id';
import { allergenLabel, areaLabel, modeLabel } from '@/lib/labels';
import { checkMessageLength } from '@/lib/text';
import { formatClock, formatDate, timeZoneLabel } from '@/lib/time';
import { useCountdown } from '@/lib/useCountdown';
import { config } from '@/lib/env';
import { clearDraft, loadDraft, saveDraft } from '@/stores/draft';
import { usePrefs } from '@/stores/prefs';
import { useSession } from '@/stores/session';
import { ChatPhaseView } from './ChatPhaseView';
import { NoticeCard, ResultBlock } from './ChatCards';
import {
  chatReducer,
  detectConditionChange,
  httpErrorAction,
  initialChatState,
  mascotStateFor,
  sendButtonFor,
  statusLineKey,
} from './chatMachine';
import { ConditionDialog } from './ConditionDialog';
import { useChatConditions } from './conditions';

/** mock 下“需要人机验证”场景：Turnstile 需要用户交互 */
function mockNeedsInteraction(): boolean {
  if (!config.mock) return false;
  try {
    return (
      (JSON.parse(sessionStorage.getItem('llm-mock-scenario') ?? '{}') as { chat?: string })
        .chat === 'verify'
    );
  } catch {
    return false;
  }
}

function HistoryTurn({
  turn,
  onAskAgain,
}: {
  turn: ConversationTurn;
  onAskAgain: (m: string) => void;
}) {
  const { t } = useTranslation();
  const agent = usePrefs((s) => s.agent);
  return (
    <>
      <div className="msg me">{turn.message}</div>
      {turn.result && !turn.result.emptyReason && <ResultBlock r={turn.result} />}
      {turn.result?.emptyReason && (
        <div className="msg ai">
          <div className="by">{t(`persona.agents.${agent}.name`)}</div>
          {turn.result.emptyReason === 'STRICT_NO_VERIFIED_DATA'
            ? t('chat.card.strictTitle')
            : t('chat.card.noCandTitle')}
        </div>
      )}
      {!turn.result && turn.state === 'COMPLETED' && (
        <NoticeCard
          testId="stale-card"
          title={t('chat.card.staleTitle')}
          actions={
            <button
              className="btn sm primary"
              type="button"
              onClick={() => onAskAgain(turn.message)}
            >
              {t('chat.card.staleAsk')}
            </button>
          }
        >
          <p>{t('chat.card.staleBody')}</p>
        </NoticeCard>
      )}
    </>
  );
}

export function ChatPage() {
  const { t } = useTranslation();
  const { id: routeId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const agent = usePrefs((s) => s.agent);
  const status = useSession((s) => s.status);
  const authed = status === 'authenticated';
  const [conds, setConds] = useChatConditions();
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [text, setText] = useState(() => loadDraft() ?? '');
  const [sentText, setSentText] = useState<string | null>(null);
  const [dialog, setDialog] = useState(false);
  const [dialogKey, setDialogKey] = useState(0);
  const openDialog = () => {
    setDialogKey((k) => k + 1);
    setDialog(true);
  };
  const [restored] = useState(() =>
    Boolean((location.state as { draftRestored?: boolean } | null)?.draftRestored),
  );
  const abortRef = useRef<AbortController | null>(null);
  const lastKey = useRef<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const ts = useTurnstile('ai_chat', mockNeedsInteraction());

  const convs = useQuery({
    queryKey: ['conversations'],
    queryFn: conversationApi.list,
    enabled: authed,
  });
  const detail = useQuery({
    queryKey: ['conversation', routeId],
    queryFn: () => conversationApi.detail(routeId!),
    enabled: authed && Boolean(routeId),
  });
  const usage = useQuery({ queryKey: ['usage'], queryFn: authApi.usage, enabled: authed });

  // 草稿：只存当前 tab 的 sessionStorage（不含 token）
  useEffect(() => saveDraft(text), [text]);
  // 用户切换会话时复位本轮状态；本页新建会话后的跳转（state.created）不复位
  const [prevRoute, setPrevRoute] = useState(routeId);
  if (prevRoute !== routeId) {
    setPrevRoute(routeId);
    if (!(location.state as { created?: boolean } | null)?.created) {
      dispatch({ type: 'reset' });
      setSentText(null);
    }
  }
  // 离开页面时中止在途流（断线会触发后端取消）
  useEffect(() => () => abortRef.current?.abort(), []);

  const len = checkMessageLength(text);
  const left = useCountdown(state.blockedUntil);
  const button = sendButtonFor(state, len.tooLong, left > 0);

  const onEvent = useCallback((e: StreamEvent) => {
    switch (e.type) {
      case 'status':
        dispatch({ type: 'status', requestId: e.requestId });
        break;
      case 'delta':
        dispatch({ type: 'delta', text: e.text });
        break;
      case 'result':
        dispatch({ type: 'result', result: e.result });
        break;
      case 'error':
        dispatch({ type: 'streamError', code: e.code });
        break;
      case 'done':
        dispatch({ type: 'done', state: e.state });
        break;
    }
  }, []);

  /** 发一轮。所有发送都来自用户点击；本函数不会自动重试 */
  const send = async (
    message: string,
    opts: { skipConfirm?: boolean; reuseKey?: boolean } = {},
  ) => {
    const trimmed = message.trim();
    if (!trimmed) return;
    if (checkMessageLength(trimmed).tooLong) {
      dispatch({ type: 'tooLong' });
      return;
    }
    if (!authed) {
      saveDraft(message);
      dispatch({ type: 'authRequired' });
      return;
    }
    if (!opts.skipConfirm) {
      const hint = detectConditionChange(trimmed);
      if (hint) {
        dispatch({ type: 'needConfirm', message: trimmed, hint });
        return;
      }
    }
    const token = ts.consume();
    if (!token) {
      dispatch({ type: 'needVerify' });
      return;
    }
    const key = opts.reuseKey && lastKey.current ? lastKey.current : uuid();
    lastKey.current = key;
    setSentText(trimmed);
    dispatch({ type: 'sent' });
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let requestId: string | null = null;
    try {
      let convId = routeId;
      let version = detail.data?.conversation.version ?? 0;
      if (!convId) {
        const c = await conversationApi.create(Array.from(trimmed).slice(0, 20).join(''));
        convId = c.id;
        version = c.version;
        navigate(`/chat/${encodeURIComponent(c.id)}`, { replace: true, state: { created: true } });
      }
      await streamRecommendation(
        {
          conversationId: convId,
          expectedConversationVersion: version,
          message: trimmed,
          conditions: conds,
          turnstileToken: token,
          idempotencyKey: key,
          signal: ctrl.signal,
        },
        (e) => {
          if (e.type === 'status') requestId = e.requestId;
          onEvent(e);
        },
      );
      setText('');
      clearDraft();
    } catch (err) {
      if ((err as Error)?.name === 'AbortError') return;
      if (isApiError(err)) {
        if (err.code === NETWORK_ERROR && requestId) {
          // 断线：主动查询原请求，不自动重发（recommendation-api §一轮选餐）
          try {
            const st = await conversationApi.status(requestId);
            if (st.result) {
              dispatch({ type: 'result', result: st.result });
              return;
            }
          } catch {
            /* 落到网络错误 */
          }
        }
        // Access Token 过期：静默续期，但不自动重发收费请求，交给用户点“重试”
        if (
          err.code === 'AUTH_REQUIRED' &&
          useSession.getState().accessToken &&
          (await refreshSession())
        ) {
          dispatch(httpErrorAction('SESSION_REFRESHED', true, null));
          return;
        }
        if (err.code === 'SESSION_REVOKED' || err.code === 'AUTH_REQUIRED') {
          saveDraft(message);
          if (err.code === 'SESSION_REVOKED') clearPrivateState(qc);
        }
        if (err.code === 'CONVERSATION_BUSY' || err.code === 'VERSION_CONFLICT') {
          void qc.invalidateQueries({ queryKey: ['conversation', routeId] });
        }
        let resetAt: string | null = null;
        if (err.code === 'USER_DAILY_QUOTA_EXCEEDED') {
          try {
            resetAt = (await qc.fetchQuery({ queryKey: ['usage'], queryFn: authApi.usage }))
              .reset_at;
          } catch {
            /* 用 Retry-After */
          }
        }
        dispatch(httpErrorAction(err.code, err.retryable, err.retryAfter, resetAt));
      } else {
        dispatch(httpErrorAction('INTERNAL_ERROR', true, null));
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      void qc.invalidateQueries({ queryKey: ['usage'] });
      void qc.invalidateQueries({ queryKey: ['conversations'] });
    }
  };

  const stop = async () => {
    const id = state.requestId;
    abortRef.current?.abort();
    dispatch({ type: 'cancelled' });
    if (id) {
      try {
        await conversationApi.cancel(id);
      } catch {
        /* 取消可重复调用，失败不影响界面 */
      }
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (button.kind === 'send' && !button.disabled) void send(text);
    }
  };

  const newChat = () => {
    abortRef.current?.abort();
    navigate('/chat');
  };

  const mascotState = mascotStateFor(state.phase);
  const lineKey = statusLineKey(state.phase);
  const statusLine = state.phase === 'result' ? t(lineKey, { count: 1 }) : t(lineKey);
  const agentName = t(`persona.agents.${agent}.name`);
  const modeShort =
    conds.allergenMode === 'STRICT' ? t('search.modeStrictShort') : t('search.modeNormalShort');
  const condChips = [
    modeLabel(conds.mode),
    conds.area ? areaLabel(conds.area) : t('chat.allAreas'),
    t('chat.chipBudget', { amount: conds.budget }),
    ...conds.allergens.map((a) =>
      t('chat.chipExclude', { name: allergenLabel(a), mode: modeShort }),
    ),
  ];
  const turns = (detail.data?.turns ?? []).filter((x) => x.requestId !== state.requestId);
  const tz = timeZoneLabel();

  const sendButton = (): ReactNode => {
    switch (button.kind) {
      case 'stop':
        return (
          <button className="btn primary" type="button" onClick={() => void stop()}>
            {t('chat.stop')}
          </button>
        );
      case 'waiting':
        return (
          <button className="btn primary" type="button" disabled>
            {t('chat.waiting')}
          </button>
        );
      case 'loginFirst':
        return (
          <Link className="btn primary" to="/login" state={{ from: location.pathname }}>
            {t('chat.sendAfterLogin')}
          </Link>
        );
      case 'countdown':
        return (
          <button className="btn primary" type="button" disabled>
            {t('chat.sendIn', { seconds: left })}
          </button>
        );
      case 'until':
        return (
          <button className="btn primary" type="button" disabled>
            {t('chat.sendAt', { time: formatClock(new Date(button.until).toISOString()) })}
          </button>
        );
      default:
        return (
          <button
            className="btn primary"
            type="button"
            disabled={button.disabled || !text.trim()}
            onClick={() =>
              void send(text, {
                reuseKey: ['busy', 'challengeFailed', 'verify'].includes(state.phase),
              })
            }
          >
            {t('chat.send')}
          </button>
        );
    }
  };

  return (
    <div className="chat">
      <aside className="side" aria-label={agentName}>
        <div className="stagebox tone">
          <SydneySkyline mini />
          <Mascot agent={agent} state={mascotState} kind="bust" />
        </div>
        <div className="who">
          <h2 className="h-serif">{agentName}</h2>
          <div className="src">
            {t('persona.archetype', { value: t(`persona.agents.${agent}.archetype`) })}
          </div>
          <div className="state-line" aria-live="polite" data-testid="state-line">
            {statusLine}
          </div>
          <AgentPicker />
        </div>
        <nav className="hist" aria-label={t('chat.history')}>
          <div className="src" style={{ margin: '6px 0' }}>
            {t('chat.history')}
          </div>
          <ul>
            {(convs.data ?? []).map((c) => (
              <li key={c.id}>
                <Link
                  to={`/chat/${encodeURIComponent(c.id)}`}
                  aria-current={c.id === routeId ? 'page' : undefined}
                >
                  {c.title} · {formatDate(c.createdAt).slice(5)}
                </Link>
              </li>
            ))}
          </ul>
          {authed && !convs.data?.length && <p className="src">{t('chat.noHistory')}</p>}
          <button
            className="btn sm ghost"
            type="button"
            style={{ marginTop: 8, width: '100%' }}
            onClick={newChat}
          >
            {t('chat.newChat')}
          </button>
        </nav>
      </aside>
      <section className="chat-main" aria-label={t('chat.title')}>
        <h1 className="vh">{t('chat.title')}</h1>
        <div className="mini-who">
          <div className="av">
            <Mascot agent={agent} state={mascotState} kind="bust" />
          </div>
          <div>
            <b>{agentName}</b>
            <div className="src" aria-hidden="true">
              {statusLine}
            </div>
          </div>
          <Link className="btn sm ghost" to="/account" style={{ marginLeft: 'auto' }}>
            {t('chat.switchAgent')}
          </Link>
        </div>
        <div className="conds">
          <span className="lbl">{t('chat.conds')}</span>
          {condChips.map((c) => (
            <span key={c} className="chip on">
              {c}
            </span>
          ))}
          <button
            className="btn sm ghost"
            type="button"
            style={{ marginLeft: 'auto' }}
            onClick={openDialog}
          >
            {t('chat.editConds')}
          </button>
        </div>
        <div className="msgs" data-testid="messages">
          {restored && text && turns.length === 0 && !sentText && (
            <div className="banner" role="status">
              {t('chat.draftRestored')}
            </div>
          )}
          {turns.length === 0 && !sentText && (
            <div className="msg ai">
              <div className="by">{agentName}</div>
              {t(`persona.agents.${agent}.hello`)}
            </div>
          )}
          {turns.map((turn) => (
            <HistoryTurn
              key={turn.requestId}
              turn={turn}
              onAskAgain={(m) => void send(m, { skipConfirm: true })}
            />
          ))}
          {sentText && state.phase !== 'confirm' && <div className="msg me">{sentText}</div>}
          <ChatPhaseView
            state={state}
            agentName={agentName}
            conds={condChips.join(' · ')}
            limit={usage.data?.limit ?? 20}
            tz={tz}
            onEditConds={openDialog}
            onKeep={() =>
              state.pendingMessage && void send(state.pendingMessage, { skipConfirm: true })
            }
            onResend={(reuseKey) =>
              sentText && void send(sentText, { skipConfirm: true, reuseKey })
            }
            onStopActive={() => void stop()}
            onFocusInput={() => textareaRef.current?.focus()}
          />
        </div>
        <div className="composer">
          {authed && (config.turnstileMode === 'live' || !ts.ready) && (
            <div>
              {state.phase === 'verify' && (
                <p className="src" style={{ margin: '0 0 6px' }}>
                  {t('chat.turnstileManaged')}
                </p>
              )}
              {ts.element}
            </div>
          )}
          <div className="row">
            <label className="vh" htmlFor="chat-input">
              {t('chat.inputLabel')}
            </label>
            <textarea
              id="chat-input"
              ref={textareaRef}
              rows={1}
              value={text}
              placeholder={t('chat.placeholder')}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKeyDown}
              aria-invalid={len.tooLong || undefined}
              aria-describedby="chat-hint"
            />
            {sendButton()}
          </div>
          <div className="hint" id="chat-hint">
            <span>{t('chat.hint')}</span>
            <span className={len.tooLong ? 'num over' : 'num'} data-testid="counter">
              {usage.data
                ? t('chat.counter', {
                    used: usage.data.requests,
                    limit: usage.data.limit,
                    count: len.codePoints,
                  })
                : t('chat.counterAnon', { count: len.codePoints })}
            </span>
          </div>
        </div>
      </section>
      <ConditionDialog
        key={dialogKey}
        open={dialog}
        value={conds}
        onCancel={() => setDialog(false)}
        onConfirm={(c) => {
          setConds(c);
          setDialog(false);
          if (state.phase === 'confirm') dispatch({ type: 'confirmDismissed' });
        }}
      />
    </div>
  );
}
