import { act, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { recoveryTiming } from '@/api/chat';
import { mockDb } from '@/mocks/db';
import { server } from '@/mocks/node';
import { setScenario, type ChatScenario } from '@/mocks/scenario';
import { useSession } from '@/stores/session';
import { renderRoute } from '@/test/render';

/**
 * 评审 P0/P1 的聊天主流程回归：幂等键复用规则、断流只 GET 查询、多轮版本、
 * 统一发送闸门、并发恢复、身份切换（docs/04-reviews/frontend-web-review-*.md）。
 */
const STREAM = '*/api/v1/recommendations/stream';
const RESULT = '以下卡片由后端按目录复核过价格和来源';
const INPUT = '给 AI 娘发消息';

interface Sent {
  key: string;
  body: {
    conversationId: string;
    expectedConversationVersion: number;
    message: string;
    filters: Record<string, string>;
  };
}

/** 记下每次推荐 POST 的幂等键和请求体；不返回响应，交给默认 mock 继续处理 */
function recordStreams(): Sent[] {
  const sent: Sent[] = [];
  server.use(
    http.post(STREAM, async ({ request }) => {
      sent.push({
        key: request.headers.get('Idempotency-Key') ?? '',
        body: (await request.clone().json()) as Sent['body'],
      });
    }),
  );
  return sent;
}

async function send(text: string, scenario?: ChatScenario, path = '/chat') {
  if (scenario) setScenario({ chat: scenario });
  const r = renderRoute(path, { loggedIn: true });
  await r.user.type(await screen.findByLabelText(INPUT), text);
  await r.user.click(screen.getByRole('button', { name: '发送' }));
  return r;
}

const stateLine = () => screen.getByTestId('state-line');
const input = () => screen.getByLabelText(INPUT);

function addUser(email: string, id: number) {
  mockDb.users.set(email, { id, password: 'lunch1234', verified: true });
}

const timing = { ...recoveryTiming };
afterEach(() => Object.assign(recoveryTiming, timing));

describe('幂等键与多轮', () => {
  it('多轮对话：每轮取最新版本、换新键，不会 VERSION_CONFLICT', async () => {
    const sent = recordStreams();
    const { user } = await send('想吃热的汤面');
    await screen.findByText(RESULT, {}, { timeout: 3000 });
    expect(input()).toHaveValue('');
    await user.type(input(), '再来一个热的');
    await user.click(screen.getByRole('button', { name: '发送' }));
    await waitFor(() => expect(sent).toHaveLength(2));
    await waitFor(() => expect(stateLine()).toHaveTextContent('找到了'), { timeout: 3000 });
    expect(screen.queryByTestId('error-card')).toBeNull();
    expect(sent[1]!.body.conversationId).toBe(sent[0]!.body.conversationId);
    expect(sent[1]!.body.expectedConversationVersion).toBe(
      sent[0]!.body.expectedConversationVersion + 1,
    );
    expect(sent[1]!.key).not.toBe(sent[0]!.key);
  });

  it('网络断开后点重试：沿用同一个键和版本（Java 会 replay，不会再扣一次）', async () => {
    let failed = false;
    server.use(
      http.post(STREAM, () => {
        if (failed) return undefined;
        failed = true;
        return HttpResponse.error();
      }),
    );
    // 后注册的先执行：记录器要看到两次请求
    const sent = recordStreams();
    const { user } = await send('想吃热的汤面');
    expect(await screen.findByText(/网络断了/)).toBeInTheDocument();
    expect(input()).toHaveValue('想吃热的汤面');
    await user.click(screen.getByRole('button', { name: '重试' }));
    expect(await screen.findByText(RESULT, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(sent).toHaveLength(2);
    expect(sent[1]!.key).toBe(sent[0]!.key);
    expect(sent[1]!.body.expectedConversationVersion).toBe(
      sent[0]!.body.expectedConversationVersion,
    );
  });

  it('准入前失败（AI 忙）：输入保留；内容没变时重发沿用同一个键', async () => {
    const sent = recordStreams();
    const { user } = await send('想吃热的汤面', 'busy');
    await screen.findAllByText('现在太忙了');
    expect(input()).toHaveValue('想吃热的汤面');
    setScenario({ chat: 'result' });
    await user.click(screen.getByRole('button', { name: '稍后重试' }));
    expect(await screen.findByText(RESULT, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(sent.map((s) => s.key)).toEqual([sent[0]!.key, sent[0]!.key]);
    expect(input()).toHaveValue('');
  });

  it('改过消息再发：换新键', async () => {
    const sent = recordStreams();
    const { user } = await send('想吃热的汤面', 'busy');
    await screen.findAllByText('现在太忙了');
    setScenario({ chat: 'result' });
    await user.type(input(), '，要快');
    await user.click(screen.getByRole('button', { name: '发送' }));
    await screen.findByText(RESULT, {}, { timeout: 3000 });
    expect(sent).toHaveLength(2);
    expect(sent[1]!.key).not.toBe(sent[0]!.key);
  });

  it('不吃的肉类作为 excludeProteins 发给后端', async () => {
    const sent = recordStreams();
    const { user } = renderRoute('/chat', { loggedIn: true });
    await user.click(await screen.findByRole('button', { name: '修改条件' }));
    await user.click(await screen.findByRole('checkbox', { name: '猪肉' }));
    await user.click(screen.getByRole('button', { name: '确认条件' }));
    expect(await screen.findByText(/不吃猪肉/)).toBeInTheDocument();
    await user.type(input(), '想吃热的汤面');
    await user.click(screen.getByRole('button', { name: '发送' }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]!.body.filters.excludeProteins).toBe('pork');
    expect(sent[0]!.body.filters).not.toHaveProperty('allergens');
  });

  it('确认过条件后，同一条消息再发不再被拦（P1-12）', async () => {
    const sent = recordStreams();
    const { user } = await send('不要海鲜，便宜点');
    await screen.findByText('条件变更待确认');
    expect(sent).toHaveLength(0);
    await user.click(screen.getByRole('button', { name: '去确认条件' }));
    await user.click(await screen.findByRole('button', { name: '确认条件' }));
    await user.click(screen.getByRole('button', { name: '发送' }));
    expect(await screen.findByText(RESULT, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(sent).toHaveLength(1);
  });
});

describe('断流恢复（只 GET，不重发 POST）', () => {
  it('流中途断开：查原请求拿到结果', async () => {
    recoveryTiming.intervalMs = 20;
    const sent = recordStreams();
    let gets = 0;
    server.use(
      http.get('*/api/v1/recommendations/:id', () => {
        gets += 1;
      }),
    );
    await send('想吃热的汤面', 'dropped');
    expect(await screen.findByText(RESULT, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(sent).toHaveLength(1);
    expect(gets).toBeGreaterThanOrEqual(2);
    expect(input()).toHaveValue('');
  });

  it('一直查不到终态：显示待确认卡片，可以再查一次或停止', async () => {
    Object.assign(recoveryTiming, { intervalMs: 10, timeoutMs: 40, checkAgainTimeoutMs: 30 });
    const sent = recordStreams();
    let gets = 0;
    server.use(
      http.get('*/api/v1/recommendations/:id', () => {
        gets += 1;
      }),
    );
    const { user } = await send('想吃热的汤面', 'lost');
    expect(await screen.findByTestId('pending-card', {}, { timeout: 3000 })).toBeInTheDocument();
    expect(stateLine()).toHaveTextContent('还没查到结果');
    expect(input()).toHaveValue('想吃热的汤面');
    const before = gets;
    await user.click(screen.getByRole('button', { name: '再查一次' }));
    expect(await screen.findByTestId('pending-card', {}, { timeout: 3000 })).toBeInTheDocument();
    expect(gets).toBeGreaterThan(before);
    await user.click(screen.getByRole('button', { name: '停止它' }));
    await waitFor(() => expect(stateLine()).toHaveTextContent('已停止'));
    expect([...mockDb.ledger.values()].map((e) => e.state)).toEqual(['CANCELLED']);
    expect(sent).toHaveLength(1);
  });

  it('切换到别的会话：中止旧请求，旧回调不写进新页面', async () => {
    const { router } = await send('想吃热的汤面');
    await waitFor(() => expect(stateLine()).toHaveTextContent('在查目录'));
    await act(() => router.navigate('/chat/conv-yesterday'));
    expect(await screen.findByText('这条历史推荐已隐藏')).toBeInTheDocument();
    // 原来的流本来会在约 100ms 后给出结果；中止后它不能再写进这个页面
    await new Promise((r) => setTimeout(r, 300));
    expect(screen.queryByText(RESULT)).toBeNull();
    expect(screen.queryByTestId('delta')).toBeNull();
    expect(stateLine()).toHaveTextContent('在听');
  });

  it('停止请求没送到：不说“已停止”，按结果未知处理', async () => {
    Object.assign(recoveryTiming, { intervalMs: 10, timeoutMs: 40 });
    server.use(http.post('*/api/v1/recommendations/:id/cancel', () => HttpResponse.error()));
    const { user } = await send('想吃热的汤面', 'lost');
    await screen.findByTestId('pending-card', {}, { timeout: 3000 });
    await user.click(screen.getByRole('button', { name: '停止它' }));
    expect(await screen.findByTestId('pending-card')).toBeInTheDocument();
    expect(stateLine()).not.toHaveTextContent('已停止');
  });

  it('查状态时会话失效：提示重新登录，不卡在“在查结果”', async () => {
    Object.assign(recoveryTiming, { intervalMs: 10, timeoutMs: 200 });
    server.use(
      http.get('*/api/v1/recommendations/:id', () =>
        HttpResponse.json({ code: 'SESSION_REVOKED' }, { status: 401 }),
      ),
      http.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json({ code: 'SESSION_REVOKED' }, { status: 401 }),
      ),
    );
    await send('想吃热的汤面', 'dropped');
    expect(
      await screen.findByText('登录已失效，请重新登录。草稿已保留。', {}, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(input()).toHaveValue('想吃热的汤面');
  });
});

describe('发送闸门与限额', () => {
  it('限流倒计时期间，历史卡片的“按现在的数据重新问”也不会发送', async () => {
    const sent = recordStreams();
    const { user } = await send('想吃面', 'ratelimit', '/chat/conv-yesterday');
    await screen.findAllByText('发得有点快');
    expect(screen.getByRole('button', { name: /秒后可发送/ })).toBeDisabled();
    setScenario({ chat: 'result' });
    await user.click(screen.getByRole('button', { name: '按现在的数据重新问' }));
    expect(sent).toHaveLength(1);
    expect(screen.getByTestId('rate-card')).toBeInTheDocument();
    expect(screen.queryByText('条件变更待确认')).toBeNull();
  });

  it('并发限制：查到之前的请求结束后，让用户自己点重新发送', async () => {
    const sent = recordStreams();
    const { user } = await send('想吃热的汤面', 'concurrency');
    await screen.findAllByText('上一条还在处理');
    expect(screen.getByRole('button', { name: '等待中' })).toBeDisabled();
    setScenario({ chat: 'result' });
    await user.click(screen.getByRole('button', { name: '现在再看一次' }));
    expect(await screen.findByText('上一条已经结束')).toBeInTheDocument();
    expect(sent).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: '重新发送' }));
    expect(await screen.findByText(RESULT, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(sent).toHaveLength(2);
  });

  it('额度用完且查不到重置时间：不编造时间，发送按钮显示“今日额度已用完”', async () => {
    server.use(
      http.post(STREAM, () =>
        HttpResponse.json({ code: 'USER_DAILY_QUOTA_EXCEEDED' }, { status: 429 }),
      ),
      http.get('*/api/v1/me/ai-usage', () =>
        HttpResponse.json({ code: 'INTERNAL_ERROR' }, { status: 500 }),
      ),
    );
    await send('想吃热的汤面');
    expect(await screen.findByText(/重置时间暂时查不到/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '今日额度已用完' })).toBeDisabled();
  });

  it('空结果不扣额度，也不清空输入', async () => {
    const before = mockDb.billed.get(1);
    await send('想吃热的汤面', 'empty');
    await screen.findAllByText('这次没找到');
    expect(mockDb.billed.get(1)).toBe(before);
    expect(input()).toHaveValue('想吃热的汤面');
  });
});

describe('身份变化', () => {
  it('会话失效且续期失败：提示重新登录，输入和草稿都保留给同一账号', async () => {
    server.use(
      http.post(STREAM, () => HttpResponse.json({ code: 'SESSION_REVOKED' }, { status: 401 })),
      http.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json({ code: 'SESSION_REVOKED' }, { status: 401 }),
      ),
    );
    await send('想吃热的汤面');
    expect(await screen.findByText('登录已失效，请重新登录。草稿已保留。')).toBeInTheDocument();
    expect(input()).toHaveValue('想吃热的汤面');
    expect(JSON.parse(sessionStorage.getItem('llm-chat-draft') ?? '{}')).toMatchObject({
      text: '想吃热的汤面',
      owner: 1,
    });
  });

  it('续期后发现换成了另一个账号：不显示“已续期”，旧内容随页面重建清掉', async () => {
    addUser('b@example.com', 2);
    server.use(
      http.post(STREAM, () => HttpResponse.json({ code: 'AUTH_REQUIRED' }, { status: 401 })),
      http.post('*/api/v1/auth/refresh', () =>
        HttpResponse.json({ code: 'OK', data: mockDb.issue('b@example.com') }),
      ),
    );
    await send('想吃热的汤面');
    await waitFor(() => expect(useSession.getState().user?.id).toBe(2));
    await waitFor(() => expect(screen.queryByText('想吃热的汤面')).toBeNull());
    expect(screen.queryByText(/登录已自动续期/)).toBeNull();
    expect(input()).toHaveValue('');
  });

  it('退出后换另一个账号登录：看不到上一个账号的结果和草稿', async () => {
    const { user } = await send('想吃热的汤面');
    await screen.findByText(RESULT, {}, { timeout: 3000 });
    await user.type(input(), '只给自己看的草稿');
    addUser('b@example.com', 2);
    act(() => {
      useSession.getState().signOut();
      const tok = mockDb.issue('b@example.com');
      useSession.getState().setSession(tok.accessToken, tok.user);
    });
    await waitFor(() => expect(screen.queryByText(RESULT)).toBeNull());
    expect(screen.queryByText('想吃热的汤面')).toBeNull();
    expect(input()).toHaveValue('');
  });
});
