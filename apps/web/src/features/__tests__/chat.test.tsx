import { fireEvent, screen, within } from '@testing-library/react';
import { setScenario, type ChatScenario } from '@/mocks/scenario';
import { renderRoute } from '@/test/render';

async function send(text: string, scenario?: ChatScenario) {
  if (scenario) setScenario({ chat: scenario });
  const r = renderRoute('/chat', { loggedIn: true });
  const input = await screen.findByLabelText('给 AI 娘发消息');
  await r.user.type(input, text);
  await r.user.click(screen.getByRole('button', { name: '发送' }));
  return r;
}

const stateLine = () => screen.getByTestId('state-line');

describe('聊天页', () => {
  it('未登录：发送前要求登录，草稿留在 sessionStorage', async () => {
    const { user } = renderRoute('/chat');
    await user.type(await screen.findByLabelText('给 AI 娘发消息'), '想吃热的汤面');
    await user.click(screen.getByRole('button', { name: '发送' }));
    expect(await screen.findByText('登录后才能问 AI 娘')).toBeInTheDocument();
    expect(sessionStorage.getItem('llm-chat-draft')).toContain('想吃热的汤面');
    expect(screen.getByRole('link', { name: '登录后发送' })).toBeInTheDocument();
  });

  it('正常推荐：显示复核过的卡片，不显示模型名', async () => {
    const { router } = await send('想吃热的汤面，不要太辣');
    expect(
      await screen.findByText('以下卡片由后端按目录复核过价格和来源', {}, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '查看菜品' })).toBeInTheDocument();
    expect(router.state.location.pathname).toMatch(/^\/chat\/conv-/);
    expect(document.body.textContent).not.toMatch(/模型[:：]/);
    expect(stateLine()).toHaveTextContent('找到了');
  });

  it('消息提到新条件：先确认，不直接发送', async () => {
    await send('不要海鲜，便宜点');
    expect(await screen.findByText('条件变更待确认')).toBeInTheDocument();
    expect(screen.queryByText('以下卡片由后端按目录复核过价格和来源')).toBeNull();
  });

  it('超长消息：计数变红、发送禁用，不发请求', async () => {
    const { user } = renderRoute('/chat', { loggedIn: true });
    const input = await screen.findByLabelText('给 AI 娘发消息');
    fireEvent.change(input, { target: { value: 'a'.repeat(2001) } });
    expect(screen.getByTestId('counter')).toHaveClass('over');
    expect(screen.getByRole('button', { name: '发送' })).toBeDisabled();
    await user.keyboard('{Enter}');
    expect(screen.queryByText('以下卡片由后端按目录复核过价格和来源')).toBeNull();
  });

  it.each<[ChatScenario, string]>([
    ['empty', '这次没找到'],
    ['strict', '严格模式下没有核实过的菜'],
    ['changed', '菜单刚变了'],
    ['ratelimit', '发得有点快'],
    ['quota', '今天的额度用完了'],
    ['busy', '现在太忙了'],
    ['concurrency', '上一条还在处理'],
    ['challenge', '人机验证没通过'],
    ['toolong', '消息太长了'],
    ['invalid', '这次没整理出可靠的结果。'],
  ])('场景 %s → %s', async (scenario, text) => {
    await send('想吃面', scenario);
    expect((await screen.findAllByText(text, {}, { timeout: 3000 })).length).toBeGreaterThan(0);
    expect(document.body.textContent).not.toMatch(/模型[:：]/);
  });

  it('额度用完：没有重试按钮，发送按钮禁用', async () => {
    await send('想吃面', 'quota');
    await screen.findAllByText('今天的额度用完了');
    expect(screen.queryByRole('button', { name: '重试' })).toBeNull();
    const composer = screen.getByLabelText('给 AI 娘发消息').closest('form') ?? document.body;
    const btn = within(composer as HTMLElement)
      .getAllByRole('button')
      .at(-1);
    expect(btn).toBeDisabled();
  });

  it('历史结果失效：显示已隐藏卡片', async () => {
    renderRoute('/chat/conv-yesterday', { loggedIn: true });
    expect(await screen.findByText('这条历史推荐已隐藏')).toBeInTheDocument();
  });

  it('切换 AI 娘只换形象：存 localStorage', async () => {
    const { user } = renderRoute('/chat', { loggedIn: true });
    await user.click(await screen.findByRole('radio', { name: /Claude/ }));
    expect(localStorage.getItem('llm-agent')).toBe('claude');
    expect(screen.getByText(/角色原型：/)).toBeInTheDocument();
  });
});

describe('Access Token 过期', () => {
  it('流式接口 401：静默续期，不自动重发，等用户点重试', async () => {
    const { http, HttpResponse } = await import('msw');
    const { server } = await import('@/mocks/node');
    let streamCalls = 0;
    server.use(
      http.post('*/api/v1/recommendations/stream', () => {
        streamCalls += 1;
        return HttpResponse.json({ code: 'AUTH_REQUIRED', retryable: false }, { status: 401 });
      }),
    );
    await send('想吃面');
    expect(await screen.findByText(/登录已自动续期/)).toBeInTheDocument();
    expect(streamCalls).toBe(1);
    expect(screen.getByRole('button', { name: '重试' })).toBeInTheDocument();
  });
});
