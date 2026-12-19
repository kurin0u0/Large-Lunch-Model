# 测试设计与复验记录

测试使用 Temurin 21、Maven Wrapper、Python 3.12、MySQL 8.4 和 Redis 7。Java 用 Testcontainers，各轮独立数据库。工具与复跑命令见 [CI/CD 手册](../05-delivery/backend-delivery.md)。

## 先复现再修复

| 先行用例 | 旧实现的表现 | 回归位置 |
| --- | --- | --- |
| 并发刷新、邮箱压力、用途隔离、SMTP 故障与迟到补偿 | 隔离副本 11 项中 4 个 assertion 失败、2 个错误 | [AuthFlowTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/auth/AuthFlowTest.java) |
| 批量核实、原子回滚、审核人员独立、跨店误继承 | 第一轮 10 项中 3 个 assertion 失败、3 个错误。随后补并发与授权到期 | [CatalogReleaseTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogReleaseTest.java) |
| 忌口候选、排名变化、营业时间、匿名条件 GET、严格空结果 | 旧基线 22 项中新增 5 项失败，修复后再用极低预算复现空集误判。人工 UNKNOWN 覆盖阳性的两个用例也先复现失败 | [CatalogSearchTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/catalog/CatalogSearchTest.java)、[AdmissionTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/recommendation/AdmissionTest.java) |
| Agent 缓存、失效时间、并发加载、provider 与模型约束 | 新增 Java 4 个场景、Python 5 个场景在旧实现无法满足 | [AiGatewayTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/infra/recommendation/AiGatewayTest.java)、[test_service.py](../../services/ai-service/tests/test_service.py) |
| 区分在途与完成重放 | 并发相同 key 只允许一个实际 dispatch。完成重放的 result 必须与另一个实例查询的 GET 结果相同，且携带两种未知警告 | [backend-e2e.py](../../scripts/backend-e2e.py) |

## 分层验证

- 在临时 MySQL 8.4 中应用 V1–V10，装载合成 demo 和一条人工证据，再升级 V11。原指针、目录版本和证据均保留，两处核实版本均为 0。使用 TLS 1.3 连接。空库迁移另由 Flyway 和 CI 验证。
- JDK 25 运行 `./mvnw -B -ntp validate` 在 Enforcer 阶段按预期失败，提示切换 JDK 21。正常 verify 不跳过 Spotless、ArchUnit 或 OpenAPI。
- `./scripts/verify-backend.sh` 使用专属临时 Compose project 和模拟 provider。两实例分别处理请求，50 用户全局最多 5 个在途，10 tab 单账号最多 1 个，20 次重放仅 1 次 dispatch，原有 11 笔 usage 核对通过。
- 运行本地 enrichment 全量测试，包含 SQLite invariants。`verify_db.py` 52 项检查无失败，`import_catalog.py` 只读校验 99 家门店、9,910 条报价。用现有 Round 3 标注副本复算，报告写在临时目录，未改动原报告和真实数据。独立性签字仍待完成。
- 对两个 workflow 运行 actionlint，检查 `bash -n deploy/staging.sh` 和 staging Compose config。未触发部署。

## 第二轮回归与最终结果

- [AdmissionLifecycleTest](../../services/business-api/llm-bootstrap/src/test/java/com/largelunch/recommendation/AdmissionLifecycleTest.java) 首批 7 个场景在修复前有 4 个 assertion 失败、3 个错误。加入日与分钟限额、HTTP SSE 重放和 1,001 条清理边界后，10 项全部通过。
- 第二轮 AiGatewayTest 先复现 3 项失败，FastAPI 先复现 26 项失败。修复后 Java gateway 7 项和 FastAPI 80 项全部通过。认证与 HTTP 错误处理覆盖了允许和被拒绝的跨域请求。目录测试覆盖 4 类身份的管理端操作、分页和证据失效。
- 最终 clean verify 通过 89 项，无跳过。快照包含 43 个路径与 45 个操作。FastAPI 的 Ruff、format、mypy 和 80 项测试通过。enrichment 161 项通过，含 13 项 test_live_db_invariants。独立 MySQL 8.4 迁移 V1–V12 建立 52 张表，结构断言全部通过。
- 双实例 E2E 使用 mock provider，核对了门店概览、用户隔离、50 个用户中最多 5 个准入、10 个 tab 中 1 个准入、20 个重复请求中 19 个重放，以及 11 笔用量。未向真实 provider 发起推理。

在仓库根目录使用已配置的 JDK 21、Docker、uv 和 Python 3.12 环境执行以下命令。最后两行需要本地数据。

```bash
(cd services/business-api && ./mvnw -B -ntp clean verify)
(cd services/ai-service && uv sync --locked --python 3.12 && uv run --locked ruff check && uv run --locked ruff format --check && uv run --locked mypy app && uv run --locked pytest -q)
PYTHONPATH=. python3 -m pytest -q services/enrichment/tests
./scripts/verify-backend.sh
python3 services/annotation/verify_db.py
python3 tools/catalog-release/import_catalog.py
```
