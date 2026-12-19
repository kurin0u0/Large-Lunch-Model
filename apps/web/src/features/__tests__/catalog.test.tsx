import { screen, within } from '@testing-library/react';
import { setScenario } from '@/mocks/scenario';
import { renderRoute } from '@/test/render';

describe('搜索页', () => {
  it('显示门店结果，URL 条件变成标签，不显示 AI 娘', async () => {
    const { container } = renderRoute('/search?tab=restaurants&allergens=peanut');
    expect(await screen.findByText('Menya Kaze')).toBeInTheDocument();
    expect(screen.getAllByText('不含花生 · 普通').length).toBeGreaterThan(0);
    expect(container.querySelector('img.mascot')).toBeNull();
  });

  it('菜品 tab 按价格排序，加载更多', async () => {
    const { user } = renderRoute('/search?tab=dishes');
    expect(await screen.findByText(/排序：价格从低到高/)).toBeInTheDocument();
    const more = await screen.findByRole('button', { name: '加载更多' });
    const before = screen.getAllByRole('article').length;
    await user.click(more);
    await vi.waitFor(() => expect(screen.getAllByRole('article').length).toBeGreaterThan(before));
  });

  it('无结果：不自动放宽，提供移除条件', async () => {
    setScenario({ catalog: 'nomatch' });
    renderRoute('/search?tab=restaurants&maxPrice=8.00');
    expect(await screen.findByText('这些条件下没有找到门店')).toBeInTheDocument();
    expect(screen.getByText(/条件不会被自动放宽/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '清空所有条件' })).toBeInTheDocument();
  });

  it('严格模式无核实数据：没有“放宽”按钮', async () => {
    setScenario({ catalog: 'strict' });
    renderRoute('/search?tab=dishes&allergens=peanut&allergenMode=STRICT');
    expect(await screen.findByText('严格模式下还没有人工核实过的菜')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /放宽/ })).toBeNull();
  });

  it('翻页遇到 DATA_CHANGED：从第一页重新加载并提示', async () => {
    setScenario({ catalog: 'changed' });
    const { user } = renderRoute('/search?tab=dishes');
    await user.click(await screen.findByRole('button', { name: '加载更多' }));
    expect(
      await screen.findByText('目录刚刚更新过，已按新数据从第一页重新加载。'),
    ).toBeInTheDocument();
  });

  it('加载中：显示加载提示', async () => {
    setScenario({ catalog: 'loading' });
    renderRoute('/search?tab=dishes');
    expect(await screen.findByText('正在加载菜品……')).toBeInTheDocument();
  });

  it('必选项价格不全：说明原因', async () => {
    setScenario({ catalog: 'options' });
    renderRoute('/search?tab=dishes');
    expect(await screen.findByText('价格还算不出来')).toBeInTheDocument();
  });

  it('接口错误：可重试', async () => {
    setScenario({ catalog: 'error' });
    renderRoute('/search');
    expect(await screen.findByRole('button', { name: '重试' })).toBeInTheDocument();
  });
});

describe('门店页', () => {
  it('显示菜单与 AI 概览', async () => {
    renderRoute('/restaurants/menya-kaze');
    expect(
      await screen.findByRole('heading', { level: 1, name: /Menya Kaze/ }),
    ).toBeInTheDocument();
    expect(await screen.findByText('Shoyu Ramen')).toBeInTheDocument();
    expect(screen.queryByText(/模型：/)).toBeNull();
  });

  it('概览未就绪：不临时生成', async () => {
    setScenario({ catalog: 'notready' });
    renderRoute('/restaurants/menya-kaze');
    expect(await screen.findByText('这家店的概览还没准备好。')).toBeInTheDocument();
  });

  it('404', async () => {
    setScenario({ catalog: 'notfound' });
    renderRoute('/restaurants/nope');
    expect(await screen.findByText('找不到这家店，可能已下架')).toBeInTheDocument();
  });
});

describe('菜品页', () => {
  it('规格价格表与三栏过敏原，推断价不显示金额', async () => {
    const { container } = renderRoute('/menu-items/shoyu-ramen');
    expect(await screen.findByText('规格与价格')).toBeInTheDocument();
    const table = screen.getByRole('table');
    expect(within(table).getByText('AUD 16.90')).toBeInTheDocument();
    expect(within(table).queryByText('AUD 19.90')).toBeNull();
    expect(screen.getByText('✓ 已核实')).toBeInTheDocument();
    expect(screen.getByText('! 可能含')).toBeInTheDocument();
    expect(screen.getByText('? 未知')).toBeInTheDocument();
    expect(screen.getByText(/不等于门店保证/)).toBeInTheDocument();
    expect(container.querySelector('img.mascot')).toBeNull();
  });

  it('404', async () => {
    setScenario({ catalog: 'notfound' });
    renderRoute('/menu-items/nope');
    expect(await screen.findByText('找不到这道菜，可能已下架')).toBeInTheDocument();
  });
});
