# HLD：暗色主题与 AI 娘看板娘（Opus）

## 1. 模块

```mermaid
flowchart LR
  subgraph Browser
    LS[(localStorage\nllm-theme / llm-agent)]
    TP[ThemeProvider\nnext-themes]
    PP[PersonaProvider]
    TK[CSS 变量\n:root / :root data-theme=dark]
    M[Mascot]
    AP[AgentPicker]
    Pages[首页 / 聊天 / 门店 AI 概览 / 登录 / 我的]
  end
  Assets[/public/persona/agent/*.webp\n+ README 署名/]
  Chat[聊天状态 reducer\nSSE + HTTP 错误]
  LS <--> TP --> TK --> Pages
  LS <--> PP --> M
  AP --> PP
  Chat -- state --> M
  Assets --> M
  M --> Pages
```

- **主题**：`ThemeProvider` 决定 `<html data-theme>` 的值，样式只靠 CSS 变量切换，组件本身不知道当前是什么主题。
- **AI 娘**：`PersonaProvider` 保存当前角色的 key；`Mascot` 根据角色和聊天状态选出图片；`AgentPicker` 用来修改角色。
- **署名**：页脚组件和「我的」页面读取同一份署名文案（`messages/zh-CN.json`）。

## 2. 与现有系统的边界

- 后端：没有变化。聊天请求不带角色或模型信息，回答由后端配置的同一条 AI 流水线生成（[ADR 0014](../adr/0014-persona-not-model-switch-opus.md)）。
- 数据：主题和角色都只存在浏览器本地，不进入账号数据；退出登录也不清除，因为它们不属于私人缓存。
- 素材：静态文件，由前端仓库托管；授权见 [ADR 0013](../adr/0013-public-ai-chan-personas-opus.md)。将来换形象，只需要替换 `public/persona/`。

## 3. 原型中的对应

| 正式模块 | 原型里的对应部分 |
| --- | --- |
| ThemeProvider | `setTheme`、`readPref`、`matchMedia` 监听 |
| CSS 变量 | `:root` 与 `:root[data-theme="dark"]` |
| PersonaProvider | `AG` 表、`setAgent` |
| Mascot | `.mascot-slot` 和 `img.mascot`，配合 `paintMascots` |
| AgentPicker | `.agent-pick`（聊天侧栏、我的）、`#agentSel`（原型工具栏） |
