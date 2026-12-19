# 测试设计：前端 UI/UX 设计节点（Opus）

本节点没有应用代码，测试分两部分：

1. **本节点已执行**：针对原型的自动检查，先写检查、看到失败、修正后再通过。
2. **前端实现节点必须先写的测试**：从规范直接导出的用例清单，`apps/web` 动手前先按此建测试文件。

## 1. 本节点已执行的测试

脚本：[tools/prototype/check_prototype.mjs](../../tools/prototype/check_prototype.mjs)。运行：`node tools/prototype/check_prototype.mjs [--shots <目录>]`，需要 `playwright` 与 Chromium。

| 组 | 用例 | 覆盖的风险 | 数量 |
| --- | --- | --- | --- |
| 对比度 | §2.1 的 11 组文字配色按 WCAG 2.x 计算 ≥ 4.5:1 | 主色换色后可读性下降 | 11 |
| 界面 | 10 个界面 × 桌面 / 手机：界面可见、无横向滚动、可见控件都有可访问名称 | 手机布局溢出；图标按钮无名称 | 20 |
| 目录状态 | 11 个页面状态 × 搜索 / 门店 × 2 视图：至少一个状态块可见 | 某种空结果原因没有对应界面 | 44 |
| 聊天状态 | 17 个聊天状态 × 2 视图：状态行非空、看板娘状态合法、无溢出 | 错误码漏映射；角色状态错乱 | 34 |
| 模式 | 切到外卖后门店行动与另计费用切换 | 外卖仍显示“打开地图导航” | 2 |
| 运行 | 全程无 `pageerror` / console error | 原型脚本错误 | 每视图 1 |

**红 → 绿记录**

| 轮次 | 结果 | 处理 |
| --- | --- | --- |
| 1 | `110 checks, 1 failed`：`primary on paper 4.47 < 4.5` | 主色 `#3577BD` → `#3272B6`，同步规范、设计说明、原型 |
| 2 | 增加 `primary on paper-2` 一组后 `111 checks, 0 failed` | — |

链接检查：解析仓库内全部 `.md` / `.html` 的相对链接，结果 0 个死链。

## 2. 前端实现节点的测试先行清单

用例编号对应规范章节。实现节点须先建测试文件并看到失败，再写组件。

### 2.1 单元 / 组件测试（Vitest + React Testing Library）

| 编号 | 用例 | 规范 | 建议文件 |
| --- | --- | --- | --- |
| U-01 | `<Mascot state>` 四种状态渲染对应静止帧；`prefers-reduced-motion` 下无动画 class | §3.4 | `components/persona/Mascot.test.tsx` |
| U-02 | 聊天 reducer：SSE `status → delta → result → done` 依次进入 thinking → speaking → result | §6.1 | `features/chat/chatReducer.test.ts` |
| U-03 | 聊天 reducer：每个错误码（`USER_RATE_LIMITED`、`USER_CONCURRENCY_LIMITED`、`USER_DAILY_QUOTA_EXCEEDED`、`AI_CAPACITY_EXHAUSTED`、`AI_TEMPORARILY_UNAVAILABLE`、`BOT_VERIFICATION_FAILED`、`AUTH_REQUIRED`、`DATA_CHANGED`、400 超长）映射到 §6.1 对应状态与按钮文案 | §6.1 | 同上 |
| U-04 | `emptyReason=NO_CANDIDATES` 与 `STRICT_NO_VERIFIED_DATA` 映射到两种不同提示，严格提示不含“切到普通模式”按钮 | §6.1、ADR 0011 | 同上 |
| U-05 | `warnings` 中 `ALLERGEN_UNKNOWN:peanut` 渲染为对应卡片上的“? 花生未知”警告行 | §5.5 | `features/chat/RecommendationCard.test.tsx` |
| U-06 | 字数计数：按 code point 计 2,000，并校验 4,000 UTF-8 字节；emoji 与中文混排边界 | §5.5 | `features/chat/messageLimit.test.ts` |
| U-07 | 价格组件：`null` 显示“价格未知”且不用主色；未知费用显示“未知”不显示 0 | §5.3、§5.4 | `components/price/Price.test.tsx` |
| U-08 | 价格条件标签：STANDARD、GUEST、MEMBER_ONLY、PROMO、UNKNOWN、照片推断 | §5.4 | 同上 |
| U-09 | 营业状态：`HOURS_UNKNOWN` 显示“营业时间未知”；观测时间超过 90 天同样处理 | §5.3 | `features/restaurant/Hours.test.tsx` |
| U-10 | 目录状态映射：`isPending`、`isError`、404、三种 `emptyReason`、409 `DATA_CHANGED` | §6.2 | `features/catalog/catalogState.test.ts` |
| U-11 | 认证错误映射：`AUTH_RATE_LIMITED` 读 `Retry-After` 显示倒计时；`EMAIL_DELIVERY_UNAVAILABLE` 文案；`REFRESH_RETRY` 静默重试一次 | §6.3、§5.6 | `features/auth/authErrors.test.ts` |
| U-12 | 时间显示：UTC 重置时间换算为用户时区 | §7 C-3 | `lib/time.test.ts` |
| U-13 | 文案均来自 `messages/zh-CN.json`，组件中无硬编码中文（lint 规则或快照） | §7 C-1 | `messages/messages.test.ts` |

### 2.2 端到端测试（Playwright，mock 后端）

| 编号 | 用例 | 规范 |
| --- | --- | --- |
| E-01 | 键盘完成：切换 mode → 搜索 → 打开门店 → 打开菜品 → 返回门店（恢复搜索词）→ 修改条件 → 问小午发送 | §9-10 |
| E-02 | 390px 下 10 个界面无横向滚动，底部 Tab 高亮正确 | §4 G-4 |
| E-03 | 切换外卖：门店主行动、菜单标题、来源、价格切换，出现模式提示 | §5.3 |
| E-04 | 筛选抽屉：手机打开、Esc 关闭、焦点回到触发按钮 | §7 A-7 |
| E-05 | 翻页遇到 409：从第一页重载并显示提示条 | §5.2 |
| E-06 | 未登录发送：草稿保留 → 登录 → 回到聊天显示“草稿已恢复”，未自动发送 | §5.6 |
| E-07 | 额度用尽与限流：发送按钮禁用并显示时间，不自动重试 | §6.1 |
| E-08 | 退出登录：私人缓存与草稿清空，另一个标签页同步退出 | §5.7 |
| E-09 | 复用本节点的对比度与可访问名称检查（axe 规则） | §7 |
