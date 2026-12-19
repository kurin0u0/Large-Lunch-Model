# FastAPI 内部选餐服务

Java 负责身份、预算、来源许可、候选快照、配额和最终复核。Python 只在 Java 授予一次性 dispatch claim 后比较候选，无需 MySQL、Redis、JWT、邮件或对象存储凭证。浏览器只访问 Java。请在内网运行本服务，反向代理不得公开 `/internal/`。

## 本地启动

在 `services/ai-service` 使用 Python 3.12 和 uv 0.13.15。下面的测试凭证对应 Java 的 local profile，仅供本机联调。

```sh
uv sync --locked --python 3.12
export APP_ENV=local AI_PROVIDER=mock JAVA_BASE_URL=http://127.0.0.1:8080
export JAVA_TO_AI_TOKEN=local-java-to-ai-not-for-production-0000
export AI_TO_JAVA_TOKEN=local-ai-to-java-not-for-production-0000
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

单独检查可执行 `curl -fsS http://127.0.0.1:8000/health`。完整推荐需要 Java 已启动、具备已发布且允许使用的候选，并通过公开 API 完成登录和 admission。容器使用内网地址，如 `JAVA_BASE_URL=http://api:8080`。未指定 `APP_ENV` 时默认使用 `prod`。生产环境单独生成两个不同的随机凭证，各至少 32 个无空格可打印 ASCII 字符，只给对应服务注入必要配置。除 `local`、`ci` 外拒绝以 `local-` 或 `CHANGE_ME` 开头的服务凭证。配置 `OPENAI_API_KEY` 时会拒绝空值、空格和控制字符。

## Java 与 Python 的接口

除 `GET /health` 外，所有请求使用 `Authorization: Bearer <JAVA_TO_AI_TOKEN>`。Python 回调使用独立的 `AI_TO_JAVA_TOKEN`。Java 生成的 `requestId` 在两个方向保持一致。仅 local / CI 启用受保护的 `GET /internal/v1/openapi.json`。

| 接口 | 约定 |
| --- | --- |
| `GET /internal/v1/agents` | 启用的 provider、model、persona、skill 与 capabilities |
| `POST /internal/v1/recommendations/stream` | 接收已预留配额的候选快照，返回 `text/event-stream` |
| `POST /internal/v1/ai-requests/{requestId}/cancel` | 尝试取消本实例正在执行的调用。返回 `accepted`，不能用来证明模型未计费 |
| Python → Java `POST /internal/v1/ai-requests/{requestId}/claim` | 请求体为 `{}`，仅 HTTP 2xx 可继续，其他状态或网络超时停止 |
| Python → Java `POST /internal/v1/ai-requests/{requestId}/usage` | 已知 usage 时发送 `{"inputTokens":125,"outputTokens":24}`，Java 按 request ID 幂等结算，未知用量保留预留待核查 |

示例为合成数据。真实请求的 ID 必须已在 Java 获准。

```json
{
  "requestId": "fc69acd5-b049-41eb-89b8-f22b5dee1992",
  "provider": "mock",
  "task": "recommendation",
  "message": "我想吃咖喱",
  "history": [],
  "budgetCents": 2500,
  "candidates": [
    {"id":"demo-dine","name":"Yellow Curry","cents":1200,"externalAllowed":false}
  ]
}
```

- `id` 对应 Java 快照中的唯一 `priceId`。每次最多 30 个正整数分的报价，预算以 AUD 菜品小计计算。数量固定为 1。只有 ordinal、名称与整数分会进入模型候选。模型无法指定真实 ID、URL、价格或自由文本，服务校验 ordinal 和 reason code 后生成受控文案。
- `task` 默认为 `recommendation`。另支持 `overview`，由 Java 限定门店和渠道，模型只选一件代表菜，忽略个人对话。这里不负责把结果审核发布成公开概览。Persona、两套 prompt、Skill 及空 tools allowlist 见 [registry.json](app/prompts/registry.json)。
- 单条新消息最多 2,000 个 Unicode code points，且正文作为 JSON 字符串再嵌入 provider JSON 时最多 4,000 个 UTF-8 字节，不计外侧引号。普通中文字符通常占 3 字节，双引号或反斜杠在两次转义后各占 4 字节。Java 在 Turnstile 与 admission 之前检查，FastAPI 在 claim 前复查。历史最多 12 条。按序列化 UTF-8 字节数加固定余量保守估计完整输入，超过 6,000 先移除最早历史，再从末尾减少候选。如只剩一个报价且名称过长，仅在 prompt 中省略该名称，仍保留价格和本地快照中的 ID，返回 `truncated=true`。仍不符合限制会在 claim 前返回 422。输出上限为 1,000 tokens。Java 对外限制 32 KiB，Python 对附带快照的内部请求限制 256 KiB。
- 初始 HTTP 4xx / 503 表示未开始本次 provider 调用。claim 失败时保留 `409 DATA_CHANGED`、`401 SESSION_REVOKED`、`403 SOURCE_NOT_PERMITTED` 三组状态与响应 `code`，不透传响应原文。已开始的 stream 发出 `status`、`result` 或 `error`、`done`。每个 `data` 都有 `requestId` 和递增的 `seq`。等待期间每 15 秒发送 SSE 注释。结构化答案校验完成后一次发出，Java 再按原始快照校验价格、条件和版本。
- `result` 包含 `id`、`quantity`、`reason`、`model`、`truncated`、`usage` 和 `usageReported`。回调失败时 Java 仍可按结果中的同一份 usage 结算。provider deadline 为 60 秒。连接断开、超时和未知用量不得触发自动重试或静默换模型。
- 用量按实际回执结算，输入和输出各接受 0 到 2,147,483,647 的整数。超出 6,000 / 1,000 的预留估计仍按实际数上报。claim 后在开始调用前已取消、连接建立失败或等待连接池超时会报告零用量。对 400、401、403、404、429，只有明确的 JSON 拒绝且无 usage 字段时才报告零。若错误响应带有效 usage，仍按回执结算。无回执的 5xx、读超时、推理中断和畸形用量保留待核账状态。
- `AI_MAX_ACTIVE_PER_PROVIDER` 控制单实例在途数，默认 5，超额立即拒绝。跨实例上限由 Java 的 MySQL ledger 保证。取消请求需到达持有任务的实例。Java 端 `AI_BASE_URL` 和以逗号分隔的 `AI_CONTROL_URLS` 合计最多 5 个不同的 HTTP(S) origin，禁止路径、用户信息、query 和 fragment。配置不合法时拒绝启动。

## Provider 与测试

默认 `mock` 使用固定模型名 `deterministic-v1` 和模拟用量，无需模型凭证。要使用 HTTPX adapter，请在 Java 和 Python 同时设 `AI_PROVIDER=openai`，Python 另设 `AI_ALLOW_EXTERNAL=true` 与 `OPENAI_API_KEY`，所有候选的 `externalAllowed` 都必须由 Java 根据来源许可明确授权。未知许可拒绝转发。用户自由文本会经过常见邮箱、地址、手机号和 URL 的规则遮盖，可能仍含个人信息，启用前需完成隐私及来源审核。常规测试仅通过本地模拟 HTTP transport 校验 adapter，从未要求真实 key 或外部调用。正式启用前仍需受控 live smoke。

### 模型选择与展示

仅在 Python 侧配置模型。以下为默认值，单独设置它们不会开启外部调用。

```sh
export OPENAI_MODEL=gpt-4.1-mini-2025-04-14
export OPENAI_MODEL_ALLOWLIST='["gpt-4.1-mini-2025-04-14"]'
```

- `OPENAI_MODEL_ALLOWLIST` 必须是含 1 至 16 个带日期的 GPT snapshot ID 的 JSON 数组。启动时检查 `OPENAI_MODEL` 是否精确匹配其中一项。更换前应核对结构化输出兼容性与成本，再调整 allowlist 和选中值，重启所有 AI 实例。
- `GET /internal/v1/agents`、provider 请求与成功的 SSE `result.model` 使用同一个模型名。provider 返回其他模型名时，已知 usage 仍上报，结果按 `INVALID_MODEL_OUTPUT` 拒绝，不重试。
- Java 的公开 `GET /api/v1/agents` 只缓存展示字段。各实例独立缓存 60 秒，刷新失败后等待 5 秒再试。连接错误、超时或 HTTP 5xx 时可回退到 5 分钟内成功获取的值。首次失败、缓存超龄、鉴权失败或响应结构不符时返回 503。缓存不参与推荐 admission、来源许可或计费。

```sh
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy app
uv run --locked pytest -q
```

`uv.lock` 固定依赖。需要 pip 兼容文件时用 `uv export --locked --no-dev --no-hashes --no-emit-project -o requirements.txt` 同步。

2×2 本地并发验收使用两个单 worker 的 AI 实例。仅在 local / CI 且 `AI_PROVIDER=mock` 时可设 `AI_MOCK_BARRIER=true`，此时受保护的 `GET /internal/v1/mock` 提供 started、active、peak、waiting，`POST /internal/v1/mock/release` 放行，空闲时 `POST /internal/v1/mock/reset` 重置计数并重新等待。另可单独设 `AI_MOCK_DELAY_MS` 模拟 0–55,000 ms 延迟。仓库根目录的 [验收脚本](../../scripts/backend-e2e.py) 只使用专用测试项目和合成数据。
