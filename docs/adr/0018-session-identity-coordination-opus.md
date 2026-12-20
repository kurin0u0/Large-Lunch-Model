# ADR 0018 · 前端会话：多标签页共享新 token、身份纪元与退出未送达标记

**状态** 已采纳（2026-12-20，Opus）。来自 Codex P0-01、P0-02、P1-02、P1-03、P1-04 与 Antigravity P0-3、P0-4、P1-7。

**背景** Java 每次 `POST /auth/refresh` 都会轮换会话并立刻吊销旧 sid（`SessionManager.rotate`）。第一版前端只在 tab 内单飞刷新：一个 tab 刷新后，其他 tab 手里的旧 Access Token 立即失效，又各自去刷新，`REFRESH_RETRY` 和 `SESSION_REVOKED` 互相踩。另外有三个身份问题：

1. 换账号后，TanStack Query 缓存和聊天组件里还留着上一个账号的会话、推荐和草稿；
2. 401 续期后如果换成了另一个账号，原请求会用新账号重放，收费聊天请求甚至会以新账号发出；
3. 退出接口没送达时，HttpOnly Refresh Cookie 可能仍有效，下次打开页面会静默登录回来。

Access Token 仍然只能放内存（技术栈 §4），不能靠 localStorage 在 tab 间共享。

**选项**
1. 每个 tab 各自刷新，失败就要求重新登录。实现最简单，但多开 tab 会频繁掉登录。
2. 把 token 写进 localStorage 共享。违反技术栈 §4，排除。
3. 用 Web Locks 让各 tab 排队刷新，拿到新 token 的 tab 通过同源 `BroadcastChannel` 把新 token 发给其他 tab（只在内存里传），排到锁的 tab 先看自己的 token 是否已被换新，换过就不再轮换。

**决定** 采用第 3 种，并加上身份纪元和退出未送达标记。

- `api/authChannel.ts`：频道 `llm-auth`，消息 `session`（新 token 与用户）和 `logout`。用 tab id 过滤自己发的消息。没有 `BroadcastChannel` 时退化为选项 1。
- `refreshSession({ staleToken })`：tab 内单飞，跨 tab 用 `navigator.locks.request('llm-auth-refresh')`。排到时如果内存 token 已经不是 `staleToken`，直接用新的。`REFRESH_RETRY`（Java 返回 401）等 800 ms 后最多再试一次。
- 公开目录接口不带 `Authorization`（`skipAuth`）。Java 只要看到 Bearer 就会校验，已被轮换掉的旧 token 会让公开接口也 401。
- **身份纪元** `epoch`：主动退出、或换成另一个账号登录时加 1。会话只是过期（续期失败）时不变，并保留 `lastUserId`。
  - 私人查询的 key 都带用户 id（`privateKeys.*(uid)`），换账号时移除旧账号的私人缓存；
  - 聊天页按纪元重建（`<ChatView key={epoch} />`），旧账号的输入、消息、卡片和在途请求一起丢弃；
  - 迟到的刷新结果在纪元已变或退出未送达时丢弃，不能恢复登录；
  - Axios 拦截器在续期后发现换了账号时抛 `IDENTITY_CHANGED`，不重放原请求。
- **草稿归属**：草稿记下归属账号。会话过期时仍归上一个账号，同一账号重新登录后恢复；换账号时丢弃；主动退出时清空。
- **退出未送达**：`POST /auth/logout` 失败时，本机照样清掉登录，并在 localStorage 写 `llm-logout-pending=1`（只有这个标记，不含任何凭证），界面提示风险。有这个标记时启动不做静默刷新；用户再次登录前先补发一次退出，成功后清掉标记。

**后果**
- 多开 tab 不再互相把对方挤下线；同一账号的新 token 只在同源 tab 的内存之间传递。
- 换号、退出、过期三种情况的处理分开：换号和退出清空旧账号的一切，过期保留草稿给同一账号。
- 多了一个 localStorage 键 `llm-logout-pending`，值固定为 `1`，在 [Spec](../frontend-web/spec-opus.md) 的存储表里登记。
- 测试：`src/api/__tests__/http.test.ts`（staleToken、刷新途中退出、退出未送达、换号不重放、公开接口不带 Bearer）、`src/stores/__tests__/draft.test.ts`、`src/features/__tests__/chat-flow.test.tsx`「身份变化」三项、`auth-account.test.tsx` 退出相关两项。真实多 tab 下的 Web Locks 行为只能在浏览器里人工验证，记在 [AC](../frontend-web/ac-opus.md)。
