import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { server } from '@/mocks/node';
import { setScenario } from '@/mocks/scenario';
import { isLogoutPending } from '@/stores/logoutPending';
import { useSession } from '@/stores/session';
import { renderRoute } from '@/test/render';

describe('登录', () => {
  it('成功后 token 只在内存，不进任何 storage', async () => {
    const { user, router } = renderRoute('/login');
    await user.type(await screen.findByLabelText('邮箱'), 'demo@example.com');
    await user.type(screen.getByLabelText('密码'), 'lunch1234');
    await user.click(screen.getByRole('button', { name: '登录' }));
    await vi.waitFor(() => expect(useSession.getState().status).toBe('authenticated'));
    const token = useSession.getState().accessToken as string;
    expect(token).toBeTruthy();
    for (const store of [localStorage, sessionStorage]) {
      for (let i = 0; i < store.length; i += 1) {
        const k = store.key(i) as string;
        expect(store.getItem(k)).not.toContain(token);
      }
    }
    await vi.waitFor(() => expect(router.state.location.pathname).not.toBe('/login'));
  });

  it('密码错误给出明确提示', async () => {
    setScenario({ auth: 'creds' });
    const { user } = renderRoute('/login');
    await user.type(await screen.findByLabelText('邮箱'), 'demo@example.com');
    await user.type(screen.getByLabelText('密码'), 'wrongpass1');
    await user.click(screen.getByRole('button', { name: '登录' }));
    expect(await screen.findByText('邮箱或密码不对。')).toBeInTheDocument();
  });

  it('限流：显示还要等多久，等待期间登录按钮禁用', async () => {
    setScenario({ auth: 'authlimit' });
    const { user } = renderRoute('/login');
    await user.type(await screen.findByLabelText('邮箱'), 'demo@example.com');
    await user.type(screen.getByLabelText('密码'), 'lunch1234');
    await user.click(screen.getByRole('button', { name: '登录' }));
    expect(await screen.findByText('尝试太频繁了。')).toBeInTheDocument();
    expect(screen.getByTestId('rate-wait')).toHaveTextContent(/还要等/);
    expect(screen.getByRole('button', { name: '登录' })).toBeDisabled();
  });

  it('退出没送达时：先补发退出，再登录', async () => {
    localStorage.setItem('llm-logout-pending', '1');
    let logouts = 0;
    server.use(
      http.post('*/api/v1/auth/logout', () => {
        logouts += 1;
        return HttpResponse.json({ code: 'OK', data: null });
      }),
    );
    const { user } = renderRoute('/login');
    await user.type(await screen.findByLabelText('邮箱'), 'demo@example.com');
    await user.type(screen.getByLabelText('密码'), 'lunch1234');
    await user.click(screen.getByRole('button', { name: '登录' }));
    await vi.waitFor(() => expect(useSession.getState().status).toBe('authenticated'));
    expect(logouts).toBe(1);
    expect(isLogoutPending()).toBe(false);
  });

  it('邮箱格式不对不发请求', async () => {
    const { user } = renderRoute('/login');
    await user.type(await screen.findByLabelText('邮箱'), 'not-an-email');
    await user.click(screen.getByRole('button', { name: '登录' }));
    expect(await screen.findByText('请输入有效的邮箱地址')).toBeInTheDocument();
    expect(useSession.getState().status).not.toBe('authenticated');
  });
});

describe('注册三步', () => {
  it('邮箱 → 6 位验证码（可整段粘贴）→ 密码', async () => {
    const { user } = renderRoute('/register');
    await user.type(await screen.findByLabelText('邮箱'), 'new@example.com');
    await user.click(screen.getByRole('button', { name: '发送 6 位验证码' }));
    const first = await screen.findByLabelText('第 1 位');
    await user.click(first);
    await user.paste('123456');
    expect(screen.getByLabelText('第 6 位')).toHaveValue('6');
    await user.click(screen.getByRole('button', { name: '下一步' }));
    const pw = await screen.findByLabelText(/新密码|密码/);
    await user.type(pw, 'lunch1234');
    await user.click(screen.getByRole('button', { name: '完成注册' }));
    await vi.waitFor(() => expect(useSession.getState().status).toBe('authenticated'));
  });

  it('验证码错误', async () => {
    setScenario({ auth: 'badcode' });
    const { user } = renderRoute('/register');
    await user.type(await screen.findByLabelText('邮箱'), 'new@example.com');
    await user.click(screen.getByRole('button', { name: '发送 6 位验证码' }));
    await user.click(await screen.findByLabelText('第 1 位'));
    await user.paste('000000');
    await user.click(screen.getByRole('button', { name: '下一步' }));
    const pw = await screen.findByLabelText(/新密码|密码/);
    await user.type(pw, 'lunch1234');
    await user.click(screen.getByRole('button', { name: '完成注册' }));
    expect(await screen.findByText('验证码不对')).toBeInTheDocument();
  });

  it('邮件发送失败', async () => {
    setScenario({ auth: 'mailfail' });
    const { user } = renderRoute('/register');
    await user.type(await screen.findByLabelText('邮箱'), 'new@example.com');
    await user.click(screen.getByRole('button', { name: '发送 6 位验证码' }));
    expect(await screen.findByText(/验证码邮件没发出去/)).toBeInTheDocument();
  });
});

describe('我的', () => {
  it('显示额度；外观和 AI 娘存本机', async () => {
    const { user } = renderRoute('/account', { loggedIn: true });
    expect(await screen.findByText(/\/ 20 次/)).toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: '暗色' }));
    expect(localStorage.getItem('llm-theme')).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    await user.click(screen.getByRole('radio', { name: /Gemini/ }));
    expect(localStorage.getItem('llm-agent')).toBe('gemini');
    expect(document.body.textContent).not.toMatch(/模型[:：]/);
  });

  it('退出登录清空内存会话和草稿', async () => {
    sessionStorage.setItem('llm-chat-draft', JSON.stringify({ text: 'x', savedAt: Date.now() }));
    const { user } = renderRoute('/account', { loggedIn: true });
    await user.click(await screen.findByRole('button', { name: '退出登录' }));
    await vi.waitFor(() => expect(useSession.getState().accessToken).toBeNull());
    expect(sessionStorage.getItem('llm-chat-draft')).toBeNull();
  });

  it('服务器没确认退出：本机照样清掉，提示风险，下次打开不静默恢复', async () => {
    server.use(http.post('*/api/v1/auth/logout', () => HttpResponse.error()));
    const { user } = renderRoute('/account', { loggedIn: true });
    await user.click(await screen.findByRole('button', { name: '退出登录' }));
    expect(await screen.findByTestId('logout-unconfirmed')).toBeInTheDocument();
    expect(useSession.getState().accessToken).toBeNull();
    expect(isLogoutPending()).toBe(true);
  });

  it('未登录显示引导', async () => {
    renderRoute('/account');
    expect(await screen.findByText('还没有登录')).toBeInTheDocument();
  });
});

describe('其他', () => {
  it('首页有搜索框和问 AI 入口', async () => {
    renderRoute('/');
    expect(await screen.findByRole('search')).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/模型[:：]/);
  });

  it('未知地址显示 404', async () => {
    const { container } = renderRoute('/nope');
    expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument();
    expect(container.querySelector('a[href="/"]')).not.toBeNull();
  });
});
