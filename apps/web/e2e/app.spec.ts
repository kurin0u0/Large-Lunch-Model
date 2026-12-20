import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const PAGES = [
  '/',
  '/search?tab=dishes',
  '/search?tab=restaurants',
  '/restaurants/menya-kaze',
  '/menu-items/shoyu-ramen',
  '/chat',
  '/login',
  '/register',
  '/forgot-password',
  '/account',
];

async function seriousAxeViolations(page: Page) {
  const axe = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .exclude('.mock-panel')
    .analyze();
  return axe.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
}

async function noHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test.describe('所有页面', () => {
  for (const path of PAGES) {
    test(`${path}：无横向滚动、无严重无障碍问题、不出现“模型：”`, async ({ page }) => {
      await page.goto(path);
      await expect(page.locator('main')).toBeVisible();
      await page.waitForLoadState('networkidle');
      await noHorizontalScroll(page);
      await expect(page.locator('body')).not.toContainText(/模型[:：]/);
      expect(await seriousAxeViolations(page)).toEqual([]);
    });

    // 暗色单独扫一遍（对比度在两套配色下分别计算，P2-12）
    test(`${path}：暗色无严重无障碍问题`, async ({ page }) => {
      await page.addInitScript(() => localStorage.setItem('llm-theme', 'dark'));
      await page.goto(path);
      await expect(page.locator('main')).toBeVisible();
      await page.waitForLoadState('networkidle');
      expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe('dark');
      expect(await seriousAxeViolations(page)).toEqual([]);
    });
  }
});

test('手机：聊天页能看到历史会话入口和状态朗读区', async ({ page, isMobile }) => {
  test.skip(!isMobile, '只看手机布局');
  await page.goto('/login');
  await page.getByLabel('邮箱').fill('demo@example.com');
  await page.getByLabel('密码').fill('lunch1234');
  await page.getByLabel('密码').press('Enter');
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto('/chat');
  const hist = page.locator('details.mobile-hist');
  await expect(hist).toBeVisible();
  await hist.locator('summary').click();
  await expect(hist.getByRole('link', { name: /不想吃辣/ })).toBeVisible();
  // 侧栏在手机上隐藏，但统一的 aria-live 状态区仍在可访问树里
  await expect(page.getByTestId('state-line')).toHaveAttribute('aria-live', 'polite');
  const box = await hist.locator('summary').boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
});

test('暗色：首屏无闪烁（body 出现之前已设置 data-theme）', async ({ page }) => {
  // 记下解析器创建 <body> 那一刻的主题：head 里的同步脚本 /theme-init.js 必须已经执行
  await page.addInitScript(() => {
    localStorage.setItem('llm-theme', 'dark');
    const w = window as unknown as { __themeAtBody?: string };
    new MutationObserver((_, obs) => {
      if (!document.body) return;
      w.__themeAtBody = document.documentElement.dataset.theme ?? 'unset';
      obs.disconnect();
    }).observe(document, { childList: true, subtree: true });
  });
  await page.goto('/');
  const theme = await page.evaluate(
    () => (window as unknown as { __themeAtBody?: string }).__themeAtBody,
  );
  expect(theme).toBe('dark');
  await expect(page.locator('main')).toBeVisible();
  const canvas = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue('--canvas').trim(),
  );
  expect(canvas.toLowerCase()).toBe('#0b1020');
});

test('跟随系统暗色', async ({ browser }) => {
  const ctx = await browser.newContext({ colorScheme: 'dark' });
  const page = await ctx.newPage();
  await page.goto('/');
  expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe('dark');
  await ctx.close();
});

test('搜索条件写进 URL，刷新后保留', async ({ page }) => {
  await page.goto('/search?tab=dishes&allergens=peanut&maxPrice=18.00');
  await expect(page.getByText('不含花生 · 普通').filter({ visible: true }).first()).toBeVisible();
  await page.reload();
  await expect(
    page.getByText('菜品小计 ≤ AUD 18.00').filter({ visible: true }).first(),
  ).toBeVisible();
});

test.describe('聊天流程', () => {
  test.skip(({ isMobile }) => isMobile, '桌面跑一遍完整流程');

  test('未登录 → 登录 → 草稿恢复 → 手动发送 → 推荐卡片', async ({ page }) => {
    await page.goto('/chat');
    await page.getByLabel('给 AI 娘发消息').fill('想吃热的汤面，不要太辣');
    await page.getByRole('button', { name: '发送' }).click();
    await expect(page.getByText('登录后才能问 AI 娘')).toBeVisible();
    await page.locator('.notice').getByRole('link', { name: '登录', exact: true }).click();
    await page.getByLabel('邮箱').fill('demo@example.com');
    await page.getByLabel('密码').fill('lunch1234');
    await page.getByRole('button', { name: '登录' }).click();
    await expect(page.getByText('草稿已恢复，确认后再发送。')).toBeVisible();
    await expect(page.getByLabel('给 AI 娘发消息')).toHaveValue('想吃热的汤面，不要太辣');
    await page.getByRole('button', { name: '发送' }).click();
    await expect(page.getByText('以下卡片由后端按目录复核过价格和来源')).toBeVisible();
    await expect(page).toHaveURL(/\/chat\/conv-/);
  });

  test('键盘：条件弹窗焦点进入、Esc 关闭后焦点回到按钮', async ({ page }) => {
    await page.goto('/chat');
    const edit = page.getByRole('button', { name: '修改条件' });
    await edit.focus();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('dialog')).toBeVisible();
    const inDialog = await page.evaluate(
      () => !!document.activeElement?.closest('[role="dialog"]'),
    );
    expect(inDialog).toBe(true);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(edit).toBeFocused();
  });
});

test('键盘：跳到主内容链接', async ({ page, isMobile }) => {
  test.skip(isMobile);
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: '跳到正文' });
  await expect(skip).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#main')).toBeFocused();
});

test('切换外卖：门店主行动、菜单标题随之切换并有提示', async ({ page }) => {
  await page.goto('/restaurants/menya-kaze');
  await expect(page.getByRole('link', { name: '打开地图导航' }).first()).toBeVisible();
  await page.getByRole('radio', { name: '外卖' }).first().check({ force: true });
  await expect(page.getByText(/已切换到外卖/)).toBeVisible();
  await expect(page.getByText(/前往 Uber Eats|暂无已核验的外卖平台链接/).first()).toBeVisible();
  await expect(page.getByText('外卖菜单').first()).toBeVisible();
});

test('AC 10 键盘流程：切换模式 → 搜索 → 门店 → 菜品 → 返回门店 → 修改条件 → 发送', async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile);
  // 登录态：mock 的 Refresh Cookie 用 sessionStorage 模拟
  await page.goto('/login');
  await page.getByLabel('邮箱').fill('demo@example.com');
  await page.getByLabel('密码').fill('lunch1234');
  await page.getByLabel('密码').press('Enter');
  await expect(page).not.toHaveURL(/\/login/);

  await page.goto('/');
  // 模式：方向键切换单选
  await page.getByRole('radio', { name: '堂食' }).first().focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('radio', { name: '外卖' }).first()).toBeChecked();
  await page.keyboard.press('ArrowLeft');
  await expect(page.getByRole('radio', { name: '堂食' }).first()).toBeChecked();

  // 搜索：Java 的门店关键词只匹配门店名，这里用店名搜（P2-12）
  await page.locator('#home-q').focus();
  await page.keyboard.type('Menya');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/search/);

  // 门店
  await page.getByRole('tab', { name: /门店/ }).focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/tab=restaurants/);
  const store = page.getByRole('link', { name: /Menya Kaze/ }).first();
  await store.focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/restaurants\/menya-kaze/);
  await expect(page.getByRole('heading', { level: 1, name: /Menya Kaze/ })).toBeVisible();

  // 菜品
  const dish = page.getByRole('link', { name: /Shoyu Ramen/ }).first();
  await dish.focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/menu-items\/shoyu-ramen/);
  // 路由切换在 transition 里进行：等新页面内容出现再操作，避免拿到旧页面的链接
  await expect(page.getByText('规格与价格')).toBeVisible();

  // 返回门店
  const back = page.getByRole('link', { name: /返回 Menya Kaze/ }).first();
  await back.focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/restaurants\/menya-kaze/);

  // 问 AI 娘：修改条件 → 确认 → 发送
  await page.getByRole('link', { name: '问 AI 娘' }).first().focus();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/chat/);
  await expect(page.getByLabel('给 AI 娘发消息')).toBeVisible();
  await page.getByRole('button', { name: '修改条件' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByLabel(/菜品小计上限/).focus();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('20');
  await page.getByRole('button', { name: '确认条件' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.getByText('菜品小计 ≤ AUD 20.00')).toBeVisible();
  await page.getByLabel('给 AI 娘发消息').focus();
  await page.keyboard.type('想吃热的汤面');
  await page.keyboard.press('Enter');
  await expect(page.getByText('以下卡片由后端按目录复核过价格和来源')).toBeVisible();
});
