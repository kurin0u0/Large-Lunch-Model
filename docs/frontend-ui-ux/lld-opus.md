# 详细设计：前端 UI/UX 设计节点（Opus）

本节点不涉及类、SQL、迁移与事务。LLD 给出前端实现时的组件接口、状态机、Token 与原型自身的结构，供实现节点照做。

## 1. 设计 Token（CSS 变量）

```css
:root{
  --paper:#FFFAF4; --paper-2:#EEF5FB; --ink:#26324F; --ink-2:#4E5A75;
  --primary:#3272B6; --primary-soft:#DCEAF8; --pink:#EF8FA6; --pink-soft:#FDE6EC;
  --sun:#F7C95C; --shadow:#BCD3EC; --line:#D5DFEA;
  --matcha:#4F7A55; --matcha-soft:#DDEBDB; --mustard:#8A6411; --mustard-soft:#F5E6BF;
  --radius-card:14px; --radius-pill:999px; --shadow-card:4px 4px 0 var(--shadow);
}
```

文字专用色：`pink-soft` 上用 `#9A2F4F`，`matcha-soft` 上用 `#2F5535`，`mustard-soft` 上用 `#6B4D0A`，聊天署名 `#B23A62`。

## 2. 组件接口

```ts
type MascotState = 'idle' | 'thinking' | 'speaking' | 'error';
<Mascot state={MascotState} size="hero" | "panel" | "avatar" />          // 不接收 model / provider

type DietMode = 'EXCLUDE_PRESENT' | 'STRICT';
interface ConfirmedConditions {                                           // 唯一的硬条件来源
  mode: 'DINE_IN' | 'DELIVERY';
  area?: string;
  budget?: { amount: string; currency: 'AUD'; scope: 'MENU_SUBTOTAL' };
  excludeAllergens: string[]; excludeProteins: string[];
  dietMode: DietMode;                                                     // STRICT → filters.allergenMode=STRICT
}
<ConditionsBar value={ConfirmedConditions} onEdit={() => void} />
<ConditionsDialog value onConfirm={(c: ConfirmedConditions) => void} />  // 确认后不自动发送
<RecommendationCard item warnings={string[]} />                           // warnings 取本卡片规格对应的 *_UNKNOWN:<key>
<Price value={string | null} condition="STANDARD"|"GUEST"|"MEMBER_ONLY"|"PROMO"|"UNKNOWN"|"PHOTO_INFERRED" />
<HoursBadge status="OPEN"|"CLOSED"|"HOURS_UNKNOWN" observedAt={string | null} />
<CatalogState query emptyReason />                                        // 见 §4
```

## 3. 聊天状态机

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> blocked: 前置校验失败（未登录 / 超长 / 限流 / 额度 / 并发）
    idle --> thinking: 发送（Turnstile token + Idempotency-Key）
    thinking --> speaking: delta
    thinking --> result: result
    speaking --> result: result
    thinking --> empty: result.emptyReason
    thinking --> failed: error / HTTP 4xx-5xx
    speaking --> failed: error
    thinking --> cancelled: 用户停止
    speaking --> cancelled: 用户停止
    result --> idle: done
    empty --> idle: done
    failed --> idle: 用户点重试或修改
    cancelled --> idle
    blocked --> idle: 条件解除（倒计时结束 / 登录 / 删短）
```

| 事件 / 响应 | 状态 | 规范 |
| --- | --- | --- |
| HTTP 401 `AUTH_REQUIRED` | blocked（login-required） | §6.1 |
| HTTP 400 `VALIDATION_ERROR`、413 `REQUEST_TOO_LARGE` | blocked（toolong） | §6.1 |
| HTTP 403 `BOT_VERIFICATION_FAILED` | failed（challenge-failed） | §6.1 |
| HTTP 429 `USER_RATE_LIMITED` | blocked，倒计时取 `Retry-After`，缺省 60 秒 | §6.1 |
| HTTP 429 `USER_CONCURRENCY_LIMITED` | blocked，先 `GET /recommendations/{id}` 查在途请求 | §6.1 |
| HTTP 429 `USER_DAILY_QUOTA_EXCEEDED` | blocked，重置时间取 `Retry-After` 换算本地时区 | §6.1 |
| HTTP 503 `AI_CAPACITY_EXHAUSTED` / `AI_TEMPORARILY_UNAVAILABLE` | failed（busy） | §6.1 |
| SSE `result` 且 `emptyReason=NO_CANDIDATES` | empty（无候选） | §6.1 |
| SSE `result` 且 `emptyReason=STRICT_NO_VERIFIED_DATA` | empty（严格无核实） | §6.1 |
| SSE `error` `DATA_CHANGED` | failed（data-changed） | §6.1 |
| 会话详情中结果被隐藏 | 历史结果失效说明卡 | §5.5 |

Mascot 映射：idle / blocked / empty / cancelled → `idle`；thinking → `thinking`；speaking → `speaking`；failed → `error`（`USER_CONCURRENCY_LIMITED` 例外，用 `thinking`）。

## 4. 目录状态映射

```ts
function catalogState(q, data): 'loading'|'error'|'notFound'|'changed'|'NO_MATCH'|'STRICT_NO_VERIFIED_DATA'|'REQUIRED_OPTIONS_UNKNOWN'|'ok' {
  if (q.isPending) return 'loading';
  if (q.error?.status === 404) return 'notFound';
  if (q.error?.code === 'DATA_CHANGED') return 'changed';   // 丢弃 cursor，从第一页重查
  if (q.isError) return 'error';
  if (data.items.length === 0) return data.emptyReason ?? 'NO_MATCH';
  return 'ok';
}
```

## 5. 原型结构（`docs/02-design/frontend/prototype-opus/index.html`）

| 部分 | 说明 |
| --- | --- |
| `.proto` 工具条 | 仅演示用：切换界面、目录 / 账号状态（`#pageState`）、聊天状态（`#chatState`）、手机视图 |
| `<symbol id="sydney">` | 悉尼线稿，`<use href="#sydney">` 复用 |
| `<template id="mascotTpl">` | 小午 SVG；`data-state` 控制表情组显示 |
| `section.screen#s-*` | 10 个界面，hash 路由切换；`#screen?state=…&page=…&mode=delivery&device=phone&open=…` 可直达某个状态 |
| `[data-ps]` | 目录 / 账号状态块，值为空格分隔的状态列表 |
| `.only-dine` / `.only-deliv` | 随 `body.delivery` 切换 |
| `S` 对象 | 聊天状态表：小午状态、状态行、消息区 HTML、发送按钮文案、预填输入 |

## 6. 检查脚本

`tools/prototype/check_prototype.mjs` 用 `createRequire` 加载 `playwright`，兼容全局安装。断言见 [TDD](tdd-opus.md)；退出码 0 表示全部通过，1 表示有失败；`--shots <目录>` 同时输出截图。
