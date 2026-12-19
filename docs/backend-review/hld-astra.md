# 后端评审修复 HLD

六个 Maven 模块仍组成一个 Spring Boot 应用。接口层处理 HTTP、身份、缓存头和 SSE。应用层编排会话、核实和推荐。领域层保存不可变的查询与候选。基础设施层封装 MyBatis、JDBC、Redis、Caffeine 和 FastAPI client。bootstrap 负责 profile、迁移、容器测试及 OpenAPI。common 保留统一响应和错误分类。

```mermaid
flowchart LR
    UI[调用方] --> Web[Spring MVC / Security]
    Web --> Auth[认证与会话]
    Auth --> Redis[(Redis)]
    Auth --> DB[(MySQL 8.4)]
    Auth --> Mail[SMTP]
    Web --> Search[目录与候选]
    Search --> DB
    Search --> Cache[Caffeine / Redis 门店缓存]
    Web --> Release[发布与核实]
    Release --> DB
    Web --> Rec[会话与推荐]
    Rec --> Search
    Rec --> Ledger[AdmissionLedger]
    Ledger --> DB
    Rec --> Gateway[AiGateway]
    Gateway --> AI[FastAPI]
    AI -->|claim / usage| Web
    AI --> Provider[mock 或已批准 provider]
```

## 一次推荐

1. 用用户与幂等键定位既有请求。新请求验证 Turnstile、查询当前发布与授权，筛出满足价格、渠道和忌口条件的具体报价。
2. 空集写入说明即可。非空集冻结候选，短事务内预留用户、全局和 provider 额度。模型服务成功 claim 后才可请求 provider。
3. Java 接受模型选择的候选标识，复查选中的报价、核实版本和权限，按服务端数据组装结果。已知 usage 独立结算，不能因结果失效而免除已发生的费用。
4. 重放、历史与状态查询按调用者身份读取同一份账本。只返回仍可展示的结果。普通核实不清除全站目录缓存。

## 失败与重试

CORS 在认证与请求校验之前执行。预检失败保留频率记录，允许携同一 key 重新尝试。准入成功后由 MySQL 唯一索引保护执行权，轮换认证只允许同一 family 已开始的任务继续。若断线后费用未知，释放全局和 provider 并发，保留个人限制和费用预留，等待可信回执或人工核账。

## 数据边界

Redis 管理短期验证状态和可重建缓存，MySQL 管理身份、授权、活动 release、核实和额度。缓存不能授予来源权限。入库、审核、发布和证据核实走管理 API。离线 SQLite 只做本地输入与复验。云端 CI 和多实例 E2E 使用合成数据。
