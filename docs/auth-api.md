# 认证与角色管理

客户端以 `/api/v1` 为前缀，JSON 使用 camelCase。只在内存中持有 `data.accessToken`，访问私人接口时发送 `Authorization: Bearer <accessToken>`。不要记录邮件验证码、Cookie、JWT 或密码。

## 登录与重置

| 请求 | 输入与行为 |
| --- | --- |
| `POST /auth/email-codes` | `email`、`purpose`、`turnstileToken`，action 为 `auth_email_code`。用途支持 `REGISTER`、`RESET_PASSWORD`、`VERIFY_EMAIL`。 |
| `POST /auth/register` | `email`、`password`、6 位字符串 `code`、`turnstileToken`，action 为 `auth_register`。仅授予 `ROLE_USER`，注册成功即登录。 |
| `POST /auth/login` | `email`、`password`。高风险登录另需新的 `turnstileToken`，action 为 `auth_login`。 |
| `GET /me` | 当前用户的 `id`、`email`、`emailVerified`、`roles`。 |
| `POST /auth/refresh` | 浏览器携带 `llm_refresh` Cookie。成功后轮换双 Token，旧 Access Token 同时失效。 |
| `POST /auth/logout` | 携带同一个 Cookie，撤销该设备的 token family 并清空 Cookie。重复执行返回成功。 |
| `POST /auth/password/reset` | `email`、新 `password`、`code`、`turnstileToken`，action 为 `auth_password_reset`。成功后全部设备需重新登录。 |
| `POST /auth/email/verify` | 已登录但未验证的预建账号使用 `VERIFY_EMAIL` 用途的 `code`。 |
| `POST /admin/users/{id}/disable` | 仅 `ROLE_ADMIN`，禁止禁用自己。禁用会撤销该账号的全部会话。 |

- 邮箱去除首尾空白并转小写。密码至少 8 个字符，需同时有字母与数字，UTF-8 长度 ≤ 72 bytes。使用 BCrypt cost 11。
- 同一邮箱所有用途共享 60 秒冷却与每日 10 次额度，IP 采用滚动 1 小时 30 次。Redis Lua 原子保存绑定用途和邮箱的 HMAC，10 分钟过期，连错 5 次删除。发信走 SMTP，发信失败不回退防刷计数。直接反向代理部署时应由受信网关传递经清洗的客户端 IP，并在容器配置可信代理，否则 `getRemoteAddr()` 可能是代理 IP。
- 同一邮箱或 IP 在 15 分钟内失败及在途登录达 5 次后要求 Turnstile，20 次后限流。Redis 不可用时发码、验证、登录拒绝服务。私人读写遇 Redis 故障仍按 MySQL 权威会话和角色验证，MySQL 也不可用时返回 `503`。
- 注册、登录、刷新均返回 `data.accessToken`、`data.expiresIn`（秒）、`data.user`。Refresh Cookie 仅限 `/api/v1/auth`，设置 `HttpOnly`、`SameSite=Lax` 和线上 `Secure`。刷新与退出校验 `Origin`，缺失时校验 `Referer`。刷新按账号行锁串行，已轮换的 refresh 重放会撤销整个 family。前端需跨 tab 协调刷新，避免并发刷新造成重放。收费请求禁止自动重发。

## 本地联调

在 `local` profile，`turnstileToken` 使用 `mock:<action>:<UUID>`，每次操作生成新 UUID。发送注册验证码后在本地 [Mailpit](http://127.0.0.1:8025/) 收信，使用新的 mock token 完成注册。回归测试位于 `AuthFlowTest`，使用隔离的 MySQL 8.4、Redis 7 和 Mailpit Testcontainers。

```sh
curl -sS http://127.0.0.1:8080/api/v1/auth/email-codes \
  -H 'Content-Type: application/json' \
  -d "{\"email\":\"demo@example.test\",\"purpose\":\"REGISTER\",\"turnstileToken\":\"mock:auth_email_code:$(uuidgen)\"}"
```

## 管理员初始化

先用正常注册流程验证邮箱。从仓库根目录启动受控的 MySQL 客户端会话，确认连接到目标数据库，并在同一会话内执行以下操作。将示例邮箱和角色替换为已核验的值。

```sql
SET @email = 'demo@example.test', @role = 'ROLE_ADMIN';
SOURCE tools/auth/grant-role.sql
```

`granted=1` 表示新增授权，旧会话同时撤销，需重新登录。脚本不会创建账号或修改密码。可单独授予 `ROLE_OPERATOR`、`ROLE_REVIEWER` 和 `ROLE_PUBLISHER`。数据库管理员的授权事件在 `security_audit` 中使用 `actor_id=0`。

## 非本地配置

- 每个环境分别生成高熵且互异的 `JWT_SIGNING_SECRET`、`AI_TO_JAVA_TOKEN`、`JAVA_TO_AI_TOKEN`，至少 32 bytes。多副本共享同环境密钥。本地未配置 JWT 密钥时每个进程使用随机值。轮换时将原密钥及 `JWT_KEY_ID` 转为 `JWT_PREVIOUS_SECRET`、`JWT_PREVIOUS_KEY_ID`，再发布新密钥与新 key ID。超过旧 Access Token TTL 后移除旧验证密钥。邮件验证码与现用密钥绑定，轮换时未消费的验证码需要重发。
- `JWT_ACCESS_TTL_SECONDS` 默认 900，`REFRESH_TOKEN_TTL_DAYS` 默认 7，刷新不延长 family 的绝对有效期。线上 `AUTH_COOKIE_SECURE=true`，`AUTH_ALLOWED_ORIGINS` 使用逗号分隔的 HTTPS origin，不带路径或尾斜线。配置 `SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`MAIL_FROM_ADDRESS` 与 TLS。
- 线上 `TURNSTILE_MODE=live`，只向 Java 注入 `TURNSTILE_SECRET_KEY`，以 `TURNSTILE_ALLOWED_HOSTNAMES` 列出逗号分隔的预期主机名。验证 [Cloudflare Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/) 的 success、hostname、action，附加 Redis 一次性消费。测试环境的 `test` 模式按[官方 dummy response](https://developers.cloudflare.com/turnstile/troubleshooting/testing/) 单独验证，不能代替真实 staging 验收。
