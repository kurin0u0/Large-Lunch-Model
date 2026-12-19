# LLD：暗色主题与 AI 娘看板娘（Opus）

## 1. Token

浅色和暗色的完整取值见规范 §2.1。`app/globals.css` 的结构：

```css
:root{ --paper:#FFFAF4; --surface:#FFFFFF; --ink:#26324F; --border:var(--ink); --primary:#3272B6; --on-primary:#FFFFFF; /* … */ color-scheme:light; }
:root[data-theme="dark"]{ --paper:#121A2C; --surface:#1D2944; --ink:#E8EEF7; --border:#7487AD; --primary:#8CBDF0; --on-primary:#0F1A2E; /* … */ color-scheme:dark; }
.card{ background:var(--surface); border:2px solid var(--border); box-shadow:4px 4px 0 var(--shadow); }
.btn.primary{ background:var(--primary); color:var(--on-primary); }
```

`tailwind.config.ts`：在 `colors` 里把每个语义名映射到 `var(--name)`。组件只能用这些语义类名，不能写十六进制色值。

## 2. 主题

```tsx
// app/providers.tsx
<ThemeProvider attribute="data-theme" defaultTheme="system" enableSystem storageKey="llm-theme" disableTransitionOnChange>
```

- next-themes 会在 `<head>` 里注入同步脚本，首屏不会先闪一下浅色。
- 「我的 → 外观」是一个 RadioGroup（`system` / `light` / `dark`），调用 `setTheme`。

## 3. AI 娘

```ts
type AgentKey = 'gpt' | 'claude' | 'gemini' | 'grok' | 'deepseek';
type MascotState = 'idle' | 'thinking' | 'speaking' | 'error';
type MascotKind = 'full' | 'bust' | 'avatar';

const AGENTS: Record<AgentKey, { name: string; archetype: string; hello: string }> = {
  gpt: { name: 'GPT 娘', archetype: 'OpenAI GPT', hello: '我是 GPT 娘。先说预算，我按菜品小计帮你排。' },
  // … 其余见规范 §3.3
};

function mascotSrc(agent: AgentKey, kind: MascotKind, state: MascotState): string {
  return `/persona/${agent}/${kind === 'full' ? 'full' : state}.webp`; // avatar 用 idle
}
```

- `PersonaProvider` 从 `localStorage.llm-agent` 读取；值不在 `AgentKey` 范围内时回落到 `gpt`。
- `<Mascot>` 渲染 `<img alt="" aria-hidden="true" decoding="async">`。不同 `kind` 的显示方式：
  - `full`：全身像，用 `object-fit: contain`，图片高度是容器的 150%，从顶部 6% 开始显示，相当于取膝盖以上。
  - `bust` 和 `avatar`：半身像，用 `object-fit: cover`，取 `object-position: 50% 8–10%`。
- 暗色下，`full` 立绘加 `filter: drop-shadow(0 0 1px rgba(232,238,247,.75)) drop-shadow(0 0 12px rgba(140,189,240,.18))`。
- 文案里只显示 `角色原型：${archetype}`，不得出现“模型：”。

## 4. 聊天状态到表情

| reducer 状态 | MascotState |
| --- | --- |
| `result`、`empty`、`strict-empty`、`cancelled`、`stale`、`login-required`、`verification-required`、`confirm-conditions`、`too-long` | `idle` |
| `thinking`、`concurrency-limited` | `thinking` |
| `speaking` | `speaking` |
| `data-changed`、`challenge-failed`、`rate-limited`、`quota-exceeded`、`busy`、其他 `error` | `error` |

## 5. 素材生成

素材来自 `lmy414/ai-chan-sheets` 的 `设定图/<条目>/原图切片/`，处理流程：

1. 以卡片底色 `#FAFAFD` 的连续区域作为分隔，按顺序切出「三视图」和「表情拆分」里的每张原图。切出的尺寸和上游的 `拼接布局与素材索引.json` 一致。
2. 正面全身去白底：从图片边缘做洪水填充，近白阈值为三个通道都 ≥ 243。对两侧发丝间被包住的纯白小块（≥ 400px，且位于两侧）也去掉。GPT 娘的白发、白衣服容易误伤，所以不做这一步。
3. 边缘先收缩 1px 再羽化 0.8px，然后裁到内容边界，高度缩到 900px，存成 WebP（质量 82）。
4. 半身像只缩小到最长边 640px，保留白底，存成 WebP（质量 80）。

## 6. 错误与边界

- 图片加载失败时，`<img>` 不显示，名字和状态行照常显示。是否加占位图留到正式实现时决定。
- 本机存储不可用（隐私模式）时，使用默认值，也不报错。
