import {
  useEffect,
  useReducer,
  useRef,
  useState,
  type ChangeEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { authApi } from '@/api/account';
import {
  conversationApi,
  isTerminalState,
  pollStatus,
  recoveryTiming,
  streamRecommendation,
  toFilters,
} from '@/api/chat';
import { isApiError, NETWORK_ERROR } from '@/api/errors';
import { IDENTITY_CHANGED, refreshSession } from '@/api/http';
import type { ChatConditions, ConversationDetail, RequestStatus } from '@/api/types';
import { SydneySkyline } from '@/components/SydneySkyline';
import { expireSession, privateKeys } from '@/features/auth/sessionActions';
import { useTurnstile } from '@/features/auth/useTurnstile';
import { onCatalogChanged } from '@/features/catalog/queries';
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
import { currentUserId, useSession } from '@/stores/session';
import { ChatPhaseView } from './ChatPhaseView';
import { HistoryTurn } from './HistoryTurn';
import {
  chatReducer,
  detectConditionChange,
  httpErrorAction,
  initialChatState,
  mascotStateFor,
  sendBlockedNow,
  sendButtonFor,
  statusLineKey,
} from './chatMachine';
import { ConditionDialog } from './ConditionDialog';
import { useChatConditions } from './conditions';

/** 并发限制后多久查一次用量接口（GET，不收费） */
export const CONCURRENCY_POLL_MS = 4000;

/** mock 下“需要人机验证”场景：Turnstile 需要用户交互 */
function mockNeedsInteraction(): boolean {
  // 直接比较构建期常量（而不是 config.mock），真实构建里整个函数体会被删掉，不留 mock 字符串（P2-11）
  if (import.meta.env.PUBLIC_API_MOCK !== 'true') return false;
  try {
    return (
      (JSON.parse(sessionStorage.getItem('llm-mock-scenario') ?? '{}') as { chat?: string })
        .chat === 'verify'
    );
  } catch {
    return false;
  }
}

/** 发起发送的入口：输入框 / 历史卡“按现在的数据重新问” / 错误卡重试 / 条件确认卡“按原条件” */
type SendOrigin = 'input' | 'history' | 'resend' | 'keep';

/**
 * 一次收费请求的业务快照与幂等键（P1-07）。键只在“同一账号、同一会话、同一版本、
 * 同一消息与条件”且上次结果不明或没被准入时复用；其余情况一律换新键。
 */
interface Attempt {
  key: string;
  fingerprint: string;
  convId: string;
  version: number;
  /** unknown：不知道是否已准入（断网、200 但没拿到 requestId）；preAdmission：明确没准入；admitted：已准入 */
  outcome: 'unknown' | 'preAdmission' | 'admitted';
}

/** 一次进行中的操作；所有异步回调更新界面前都要核对它（P1-08、P0-02） */
interface Op {
  ctrl: AbortController;
  uid: number;
  epoch: number;
  convId: string | null;
  requestId: string | null;
}

const condKeyOf = (c: ChatConditions) => JSON.stringify([toFilters(c), c.budget]);

/**
 * 聊天页按身份纪元重建：退出或换账号后，旧账号的输入、已发送文字、推荐卡和在途请求
 * 随组件一起丢弃（P0-01、P1-03）。
 */
export function ChatPage() {
  const epoch = useSession((s) => s.epoch);
  return <ChatView key={epoch} />;
}

function ChatView() {
  const { t } = useTranslation();
  const { id: routeId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const agent = usePrefs((s) => s.agent);
  const status = useSession((s) => s.status);
  const uid = useSession((s) => s.user?.id ?? null);
  const authed = status === 'authenticated' && uid != null;
  const [conds, setConds] = useChatConditions();
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [text, setText] = useState(() => loadDraft() ?? '');
  const [confirmed, setConfirmed] = useState<{ message: string; condKey: string } | null>(null);
  const [dialog, setDialog] = useState(false);
  const [dialogKey, setDialogKey] = useState(0);
  const openDialog = () => {
    setDialogKey((k) => k + 1);
    setDialog(true);
  };
  const [restored] = useState(() =>
    Boolean((location.state as { draftRestored?: boolean } | null)?.draftRestored),
  );
  const opRef = useRef<Op | null>(null);
  const attemptRef = useRef<Attempt | null>(null);
  const textRef = useRef(text);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const ts = useTurnstile('ai_chat', mockNeedsInteraction());

  const convs = useQuery({
    queryKey: privateKeys.conversations(uid),
    queryFn: conversationApi.list,
    enabled: authed,
  });
  const detail = useQuery({
    queryKey: privateKeys.conversation(uid, routeId),
    queryFn: () => conversationApi.detail(routeId!),
    enabled: authed && Boolean(routeId),
  });
  const usage = useQuery({
    queryKey: privateKeys.usage(uid),
    queryFn: authApi.usage,
    enabled: authed,
  });

  // 路由切到别的会话：复位本轮（本页新建会话后的跳转属于同一轮，不复位）
  const [prevRoute, setPrevRoute] = useState(routeId);
  if (prevRoute !== routeId) {
    setPrevRoute(routeId);
    if ((routeId ?? null) !== state.convId) dispatch({ type: 'reset' });
  }
  // 同时中止属于旧会话的在途请求，旧回调不会再写进新页面（P1-08）
  useEffect(() => {
    const op = opRef.current;
    if (op && op.convId !== (routeId ?? null)) {
      op.ctrl.abort();
      opRef.current = null;
    }
  }, [routeId]);
  // 离开页面（或身份纪元变化导致重建）时中止在途流；断线会触发后端取消
  useEffect(
    () => () => {
      opRef.current?.ctrl.abort();
      opRef.current = null;
    },
    [],
  );

  // 并发限制：定时用 GET 查用量，之前的请求结束后恢复发送资格（仍需用户自己点，P1-09）
  const waitingConcurrency = authed && state.phase === 'concurrency' && !state.concurrencyCleared;
  useEffect(() => {
    if (!waitingConcurrency) return;
    let stopped = false;
    const timer = setInterval(() => {
      void qc
        .fetchQuery({ queryKey: privateKeys.usage(uid), queryFn: authApi.usage, staleTime: 0 })
        .then((u) => {
          if (!stopped && u.active === 0) dispatch({ type: 'concurrencyCleared' });
        })
        .catch(() => {
          /* 下一次再查 */
        });
    }, CONCURRENCY_POLL_MS);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [waitingConcurrency, qc, uid]);

  const len = checkMessageLength(text);
  const left = useCountdown(state.blockedUntil);
  const button = sendButtonFor(state, len.tooLong, left > 0);

  const onTextChange = (e: ChangeEvent<HTMLTextAreaElement>) => {
    const v = e.target.value;
    textRef.current = v;
    setText(v);
    // 草稿只存当前 tab 的 sessionStorage，记下归属账号（不含 token）
    saveDraft(v);
  };

  /** 只有拿到真正的推荐、且输入框还是发出去的那条时才清空（P1-08、P2-1） */
  const clearInputIfUnchanged = (sent: string) => {
    if (textRef.current.trim() !== sent) return;
    textRef.current = '';
    setText('');
    clearDraft();
  };

  const startOp = (convId: string | null): Op | null => {
    const s = useSession.getState();
    if (opRef.current || s.status !== 'authenticated' || !s.user) return null;
    const op: Op = {
      ctrl: new AbortController(),
      uid: s.user.id,
      epoch: s.epoch,
      convId,
      requestId: null,
    };
    opRef.current = op;
    return op;
  };
  /**
   * 操作是否仍属于本页、本身份纪元。换号或主动退出一定会让 epoch + 1（本页随之重建），
   * 所以这里不比较用户 id：同一纪元里用户变成 null 只表示会话失效，仍要把结局告诉同一个人。
   */
  const isCurrent = (op: Op) =>
    opRef.current === op && !op.ctrl.signal.aborted && useSession.getState().epoch === op.epoch;
  /** 会话在操作途中失效（续期失败）：清私人缓存，提示重新登录，草稿保留给同一账号（P0-4） */
  const sessionLost = (op: Op) => currentUserId() !== op.uid;
  const showRevoked = () => {
    expireSession(qc);
    dispatch(httpErrorAction('SESSION_REVOKED', false, null));
  };
  const endOp = (op: Op) => {
    if (opRef.current === op) opRef.current = null;
    if (currentUserId() !== op.uid) return;
    void qc.invalidateQueries({ queryKey: privateKeys.usage(op.uid) });
    void qc.invalidateQueries({ queryKey: privateKeys.conversations(op.uid) });
    if (op.convId)
      void qc.invalidateQueries({ queryKey: privateKeys.conversation(op.uid, op.convId) });
  };

  /** 停止 / 再查一次：会话已经失效时直接提示重新登录，而不是点了没反应 */
  const startFollowUp = (convId: string | null): Op | null => {
    const op = startOp(convId);
    if (!op && useSession.getState().status !== 'authenticated') {
      dispatch(httpErrorAction('SESSION_REVOKED', false, null));
    }
    return op;
  };

  /** 把原请求的状态（GET 或 cancel 的返回）落到界面上 */
  const applyStatus = (st: RequestStatus | null, requestId: string, sent: string) => {
    if (!st || !isTerminalState(st.state)) {
      dispatch({ type: 'pending', requestId });
      return;
    }
    if (st.state === 'CANCELLED') {
      dispatch({ type: 'cancelled' });
      return;
    }
    if (st.state === 'COMPLETED' && st.result) {
      dispatch({ type: 'result', result: st.result });
      if (!st.result.emptyReason) clearInputIfUnchanged(sent);
      return;
    }
    const code = st.errorCode ?? 'INTERNAL_ERROR';
    dispatch({ type: 'streamError', code });
    if (code === 'DATA_CHANGED') void onCatalogChanged(qc);
  };

  /** 断流后查原请求：只 GET，不重发（P1-06） */
  const recover = async (op: Op, requestId: string, sent: string, timeoutMs?: number) => {
    dispatch({ type: 'recovering', requestId });
    try {
      const st = await pollStatus(requestId, { signal: op.ctrl.signal, timeoutMs });
      if (isCurrent(op)) applyStatus(st, requestId, sent);
    } catch (e) {
      if (!isCurrent(op) || (isApiError(e) && e.code === IDENTITY_CHANGED)) return;
      if (sessionLost(op)) showRevoked();
      else dispatch({ type: 'pending', requestId });
    }
  };

  /** 发一轮。所有发送都来自用户点击，统一在这里判断资格；本函数不会自动重试 */
  const send = async (message: string, origin: SendOrigin) => {
    const trimmed = message.trim();
    if (!trimmed || opRef.current || sendBlockedNow(state)) return;
    if (checkMessageLength(trimmed).tooLong) {
      dispatch({ type: 'tooLong' });
      return;
    }
    if (!authed) {
      dispatch({ type: 'authRequired' });
      return;
    }
    const condKey = condKeyOf(conds);
    if (origin === 'input' || origin === 'history') {
      const hint = detectConditionChange(trimmed);
      const ok = confirmed?.message === trimmed && confirmed.condKey === condKey;
      if (hint && !ok) {
        dispatch({ type: 'needConfirm', message: trimmed, hint });
        return;
      }
    }
    const turnstileToken = ts.consume();
    if (!turnstileToken) {
      dispatch({ type: 'needVerify' });
      return;
    }
    const op = startOp(routeId ?? null);
    if (!op) return;
    dispatch({ type: 'sent', convId: op.convId, message: trimmed });
    const fingerprint = (cid: string) => JSON.stringify([op.uid, cid, trimmed, condKey]);
    let attempt: Attempt | null = null;
    let tokenUsed: string | null = null;
    try {
      const prev = attemptRef.current;
      let convId = op.convId;
      if (convId && prev?.outcome === 'unknown' && prev.fingerprint === fingerprint(convId)) {
        // 上次不知道有没有被准入：同一个键、同一个版本再试，Java 会 replay 原请求而不会再收一次费
        attempt = prev;
      } else {
        let version: number;
        if (!convId) {
          const c = await conversationApi.create(Array.from(trimmed).slice(0, 20).join(''));
          if (!isCurrent(op)) return;
          convId = c.id;
          version = c.version;
          op.convId = c.id;
          dispatch({ type: 'bound', convId: c.id });
          qc.setQueryData<ConversationDetail>(privateKeys.conversation(op.uid, c.id), {
            conversation: c,
            turns: [],
          });
          navigate(`/chat/${encodeURIComponent(c.id)}`, { replace: true });
        } else {
          // 已有会话：每轮都取最新版本，避免多轮或别的 tab 改过之后版本过期（P1-05）
          const id = convId;
          const fresh = await qc.fetchQuery({
            queryKey: privateKeys.conversation(op.uid, id),
            queryFn: () => conversationApi.detail(id),
            staleTime: 0,
          });
          if (!isCurrent(op)) return;
          version = fresh.conversation.version;
        }
        const reuse =
          prev?.outcome === 'preAdmission' &&
          prev.fingerprint === fingerprint(convId) &&
          prev.version === version;
        attempt = {
          key: reuse ? prev.key : uuid(),
          fingerprint: fingerprint(convId),
          convId,
          version,
          outcome: 'unknown',
        };
        attemptRef.current = attempt;
      }
      // 收费请求发出前最后核对一次身份，并把当时的 token 显式交给请求（P0-02）
      tokenUsed = useSession.getState().accessToken;
      if (!isCurrent(op)) return;
      if (!tokenUsed) {
        dispatch(httpErrorAction('SESSION_REVOKED', false, null));
        return;
      }
      const current = attempt;
      const outcome = await streamRecommendation(
        {
          conversationId: current.convId,
          expectedConversationVersion: current.version,
          message: trimmed,
          conditions: conds,
          turnstileToken,
          idempotencyKey: current.key,
          accessToken: tokenUsed,
          signal: op.ctrl.signal,
        },
        (e) => {
          if (!isCurrent(op)) return;
          switch (e.type) {
            case 'status':
              op.requestId = e.requestId;
              current.outcome = 'admitted';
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
              if (e.code === 'DATA_CHANGED') void onCatalogChanged(qc);
              break;
            default:
              break;
          }
        },
      );
      if (!isCurrent(op)) return;
      // 200 但一条事件都没拿到：不知道 requestId，只能让用户用同一个键再试（会被 replay）
      current.outcome = outcome.requestId ? 'admitted' : 'unknown';
      if (outcome.result && !outcome.broken) {
        if (!outcome.result.emptyReason) clearInputIfUnchanged(trimmed);
      } else if (outcome.errorCode && !outcome.broken) {
        /* 流内错误已经显示；输入保留 */
      } else if (outcome.done && outcome.state === 'CANCELLED' && !outcome.broken) {
        dispatch({ type: 'cancelled' });
      } else if (outcome.requestId) {
        await recover(op, outcome.requestId, trimmed);
      } else {
        dispatch(httpErrorAction(NETWORK_ERROR, true, null));
      }
    } catch (err) {
      if (!isCurrent(op)) return;
      if (isApiError(err) && err.code === IDENTITY_CHANGED) return; // 换了账号：本页会随身份纪元重建
      if (!isApiError(err)) {
        dispatch(httpErrorAction('INTERNAL_ERROR', true, null));
        return;
      }
      if (attempt) {
        attempt.outcome =
          err.code === NETWORK_ERROR
            ? 'unknown'
            : err.code === 'IDEMPOTENCY_CONFLICT'
              ? 'admitted'
              : 'preAdmission';
      }
      if (err.status === 401) {
        // 推荐流不经过 Axios 拦截器：这里自己续期，但不自动重发收费请求
        const ok =
          useSession.getState().status === 'authenticated' &&
          (await refreshSession({ staleToken: tokenUsed }));
        if (!isCurrent(op)) return;
        if (ok && !sessionLost(op)) dispatch(httpErrorAction('SESSION_REFRESHED', true, null));
        else showRevoked();
        return;
      }
      // 其他接口（建会话、取版本）在途中续期失败：拦截器已清掉会话
      if (sessionLost(op)) {
        showRevoked();
        return;
      }
      if (err.code === 'CONVERSATION_BUSY' || err.code === 'VERSION_CONFLICT') {
        if (op.convId)
          void qc.invalidateQueries({ queryKey: privateKeys.conversation(op.uid, op.convId) });
      }
      if (err.code === 'DATA_CHANGED') void onCatalogChanged(qc);
      let resetAt: string | null = null;
      if (err.code === 'USER_DAILY_QUOTA_EXCEEDED') {
        try {
          resetAt = (
            await qc.fetchQuery({
              queryKey: privateKeys.usage(op.uid),
              queryFn: authApi.usage,
              staleTime: 0,
            })
          ).reset_at;
        } catch {
          /* 用 Retry-After */
        }
        if (!isCurrent(op)) return;
      }
      dispatch(httpErrorAction(err.code, err.retryable, err.retryAfter, resetAt));
    } finally {
      endOp(op);
    }
  };

  /** 停止：中止本地流，再以服务端返回的状态为准（可能已经完成，P1-09） */
  const stop = async () => {
    const running = opRef.current;
    const requestId = running?.requestId ?? state.requestId;
    const convId = running?.convId ?? state.convId;
    const sent = state.message ?? '';
    if (running) {
      running.ctrl.abort();
      opRef.current = null;
    }
    if (!requestId) {
      dispatch({ type: 'cancelled' });
      return;
    }
    const op = startFollowUp(convId);
    if (!op) return;
    try {
      const st = await conversationApi.cancel(requestId);
      if (isCurrent(op)) applyStatus(st, requestId, sent);
    } catch {
      // 停止请求没送到：原请求可能还在跑，不能说“已停止”，按结果未知处理
      if (!isCurrent(op)) return;
      if (sessionLost(op)) showRevoked();
      else dispatch({ type: 'pending', requestId });
    } finally {
      endOp(op);
    }
  };

  /** “再查一次”：仍然只 GET 原请求 */
  const checkAgain = async () => {
    const requestId = state.requestId;
    if (!requestId) return;
    const op = startFollowUp(state.convId);
    if (!op) return;
    op.requestId = requestId;
    try {
      await recover(op, requestId, state.message ?? '', recoveryTiming.checkAgainTimeoutMs);
    } finally {
      endOp(op);
    }
  };

  const checkConcurrency = async () => {
    try {
      const u = await qc.fetchQuery({
        queryKey: privateKeys.usage(uid),
        queryFn: authApi.usage,
        staleTime: 0,
      });
      if (u.active === 0) dispatch({ type: 'concurrencyCleared' });
    } catch {
      /* 稍后再看 */
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (button.kind === 'send' && !button.disabled) void send(text, 'input');
    }
  };

  const newChat = () => navigate('/chat');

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
    ...conds.excludeProteins.map((p) =>
      t('chat.chipExcludeProtein', { name: allergenLabel(p), mode: modeShort }),
    ),
  ];
  // 当前这一轮已经单独显示，历史里按 requestId 去掉同一条
  const turns = (detail.data?.turns ?? []).filter((x) => x.requestId !== state.requestId);
  const tz = timeZoneLabel();
  const hasCurrent = state.message != null;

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
      case 'quotaBlocked':
        return (
          <button className="btn primary" type="button" disabled>
            {t('chat.quotaBlocked')}
          </button>
        );
      default:
        return (
          <button
            className="btn primary"
            type="button"
            disabled={button.disabled || !text.trim()}
            onClick={() => void send(text, 'input')}
          >
            {t('chat.send')}
          </button>
        );
    }
  };

  const historyList = (
    <>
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
      {authed && convs.isSuccess && !convs.data.length && (
        <p className="src">{t('chat.noHistory')}</p>
      )}
      <button className="btn sm ghost new-chat" type="button" onClick={newChat}>
        {t('chat.newChat')}
      </button>
    </>
  );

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
          <div className="state-line" aria-hidden="true">
            {statusLine}
          </div>
          <AgentPicker />
        </div>
        <nav className="hist" aria-label={t('chat.history')}>
          <div className="src" style={{ margin: '6px 0' }}>
            {t('chat.history')}
          </div>
          {historyList}
        </nav>
      </aside>
      <section className="chat-main" aria-label={t('chat.title')}>
        <h1 className="vh">{t('chat.title')}</h1>
        {/* 两种布局共用的状态朗读区（手机端侧栏隐藏时也能读到，P2-10） */}
        <div className="vh" aria-live="polite" data-testid="state-line">
          {statusLine}
        </div>
        <div className="mini-who">
          <div className="av">
            <Mascot agent={agent} state={mascotState} kind="avatar" />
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
        {authed && (
          <details className="mobile-hist">
            <summary>{t('chat.history')}</summary>
            <nav aria-label={t('chat.history')}>{historyList}</nav>
          </details>
        )}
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
          {restored && text && turns.length === 0 && !hasCurrent && (
            <div className="banner" role="status">
              {t('chat.draftRestored')}
            </div>
          )}
          {turns.length === 0 && !hasCurrent && (
            <div className="msg ai">
              <div className="by">{agentName}</div>
              {t(`persona.agents.${agent}.hello`)}
            </div>
          )}
          {turns.map((turn) => (
            <HistoryTurn
              key={turn.requestId}
              turn={turn}
              agentName={agentName}
              onAskAgain={(m) => void send(m, 'history')}
            />
          ))}
          {state.message && <div className="msg me">{state.message}</div>}
          <ChatPhaseView
            state={state}
            agentName={agentName}
            conds={condChips.join(' · ')}
            limit={usage.data?.limit ?? 20}
            tz={tz}
            onEditConds={openDialog}
            onKeep={() => {
              const m = state.pendingMessage;
              if (!m) return;
              setConfirmed({ message: m, condKey: condKeyOf(conds) });
              void send(m, 'keep');
            }}
            onResend={() => state.message && void send(state.message, 'resend')}
            onStop={() => void stop()}
            onCheckAgain={() => void checkAgain()}
            onCheckConcurrency={() => void checkConcurrency()}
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
              onChange={onTextChange}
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
          if (state.phase === 'confirm' && state.pendingMessage) {
            // 用户已按这条消息确认过条件：同一条消息、同一组条件再发时不再拦（P1-12）
            setConfirmed({ message: state.pendingMessage, condKey: condKeyOf(c) });
            dispatch({ type: 'confirmDismissed' });
          }
        }}
      />
    </div>
  );
}
