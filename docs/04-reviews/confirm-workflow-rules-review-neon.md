审阅结论：需修改（CR）

- **评审者**：Gemini（数据 · 评审）
- **审阅位**：审阅方一
- **审阅对象**：PR #10（分支 `docs/confirm-workflow-rules-opus`，HEAD `b905857d0b558f2bafd91b7fbbb511a9ddecddf7`）
- **基线**：`origin/main`（`9c7940d`，PR #8 合并提交）
- **日期**：2026-12-25

---

## 核对结果

### 1. Owner 确认记录一致性核对

核对 `git diff origin/main...b905857` 涉及的全部 7 处确认记录及仓库其余流程/节点文档，结果如下：

| 位置 | 文件:行号 | 核对结果 |
| --- | --- | --- |
| AC-9 及节点完成说明 | `docs/collaboration-workflow/ac-opus.md:13,16` | **一致**：记明第 2 条 2026-12-21 确认、10 条全部 2026-12-25 确认，PR #8 于 2026-12-21 合入 `main`，Owner 2026-12-25 确认后本节点完成。 |
| Spec 第 6 节 | `docs/collaboration-workflow/spec-opus.md:58-60` | **一致**：标题由“待 Owner 确认”更新为“Owner 确认”，记明第 2 条 2026-12-21 选定、2026-12-25 确认全部 10 条、本节点验收完成；无失效锚点引用。 |
| 流程文档开头 | `docs/00-workflow/collaboration-process-opus.md:7` | **一致**：改为“Owner 已于 2026-12-25 全部确认”。 |
| 流程文档第 11 节 | `docs/00-workflow/collaboration-process-opus.md:233,239` | **一致**：改为“Owner 已于 2026-12-25 全部确认。以后要改，照常开单，改这一节和对应正文”，第 5 条同步补充方案原稿口径。 |
| ADR 0021 | `docs/adr/0021-role-lanes-and-author-merge-opus.md:26` | **一致**：后果第 2 条改为“Owner 已于 2026-12-25 确认”，并同步方案原稿口径。 |
| ADR 0023 | `docs/adr/0023-issues-for-requirements-and-tickets-opus.md:3` | **一致**：状态行改为“Owner 已于 2026-12-25 确认”。 |
| CHANGELOG 节点条目 | `CHANGELOG.md:25` | **一致**：按不上线部署节点规则直接写在 `## 2026-12-21 · 多 Agent 协作流程 v2 · opus` 标题下，记明 2026-12-25 确认 10 条规则、本节点完成以及 3 条 P3 建议的处理摘要。 |

全库检索未发现残留的“待 Owner 确认”“Owner 可以逐条删改”“不同意哪条”等过期表述（ADR 0022 已在 2026-12-21 写明 Owner 选定，无冲突）。`ac-opus.md:9`（AC-5）有 1 处小幅未顺带更新的表述，列在 P3-2。

### 2. 第二轮复查 3 条 P3 建议落实情况

对照 `docs/04-reviews/collaboration-workflow-rereview-neon.md:107-137`：

1. **建议 1（PR 模板 CHANGELOG 勾选文案）**：**已改到位**。`.github/pull_request_template.md:38` 已补明“（不上线部署的纯文档、流程或工具节点，直接写在节点标题下）”，与 `CHANGELOG.md:3`、`docs/00-workflow/agent-workflow.md:42`、`docs/collaboration-workflow/lld-opus.md:106` 口径一致。
2. **建议 2（`check_workflow_docs.py` 三处边界加固）**：**部分到位，存在 1 处遗漏导致 P2 问题**。
   - `PR_TEMPLATE_HEADINGS`（`tools/docs/check_workflow_docs.py:146-149`）已加入 `"## 自查"`，`lld-opus.md:125` 和 `tdd-opus.md:13` 已同步更新为“九个必需的小节”；
   - `shown()`（`tools/docs/check_workflow_docs.py:225-230`）已处理仓库外路径回退显示 `str(path)`，解决 `relative_to(ROOT)` 抛 `ValueError` 的问题；
   - `read()`（`tools/docs/check_workflow_docs.py:233-239`）已覆盖 `check_links()` 读源文件、`check_flow_prose()`、`check_flow_diagrams()`、`check_retired()` 和 `check_templates()` 读 PR 模板，但**遗漏了 `check_links()` 内部调用的 `anchors(dest)`**（`tools/docs/check_workflow_docs.py:182,265`），导致带 `#锚点` 的链接指向无读权限文件（或同名目录）时仍会抛出未捕获的 `OSError` 崩溃（见下方 P2-1）。
3. **建议 3（契约单合入三份方案原稿的审阅排除口径）**：**措辞前后一致，示例推演正确**（按审阅要求仅核对措辞一致性与推演，不评判选项）。
   - **措辞一致性**：`collaboration-process-opus.md:136`（6.3 第 3 步）、`collaboration-process-opus.md:239`（第 11 节第 5 条）、`docs/adr/0021-role-lanes-and-author-merge-opus.md:26`、`docs/collaboration-workflow/lld-opus.md:59,74`、`CHANGELOG.md:25`、`docs/collaboration-workflow/review-resolution-opus.md:63` 六处表述完全统一——均明确契约单合入的三份方案原稿不算“在这个 PR 里提交过代码”，写过原稿的角色不因此被排除，只看为本单本身写的提交。
   - **示例推演**（`docs/collaboration-workflow/lld-opus.md:74`）：场景为“Claude 的契约单，合入了三份方案原稿，改了接口”。改接口属高风险（`docs/03-specs/api/**`），需两位审阅方；排除名单仅含本单作者 Claude（三份原稿不算，故 Gemini、ChatGPT 未被排除）；审阅方一按 `Gemini → DeepSeek → Claude → ChatGPT` 取首位得 **Gemini**；审阅方二在剩余 `{ChatGPT, DeepSeek, Grok}` 中按改接口优先接口另一端负责人（前端/技术负责人 Claude 改接口，后端负责人为 ChatGPT）得 **ChatGPT（接口另一端）**。推演完全正确。

### 3. `check_workflow_docs.py` 改动及 LLD 第 8 节、TDD 第 6 节一致性

- 脚本静态编译通过，常规运行 `links` / `flow chart in prose` / `flow chart in diagrams` / `retired rules` / `templates` 五项全绿（正文 132 处、图 54 处、Markdown 103 份）。
- `lld-opus.md:127` 声明“读不了的文件（不存在或没有权限）记成一处问题，脚本不会崩溃”，`review-resolution-opus.md:62` 声明“所有读文件的地方经同一个函数，读不了时记成问题，不崩溃”，但实际代码里 `anchors()` 仍直接调用 `path.read_text()`，在“没有权限”的锚点目标文件场景下会崩溃（P2-1）。
- `tdd-opus.md:84`（用例 17）称删掉流程文档时“每项检查都报‘cannot read’”，与代码行为有轻微出入——`templates` 检查不读流程文档，实际结果为 `ok`（P3-1）。

---

## 问题清单

### P0（阻断）/ P1（高）

无（0 条）。

### P2（中，需修改）

#### 1. `check_links()` 调用的 `anchors()` 未经 `read()` 保护，指向无读权限 Markdown 锚点时会崩溃，与 LLD 第 8 节描述不符
- **文件:行号**：
  - `tools/docs/check_workflow_docs.py:178-193,264-267`
  - `docs/collaboration-workflow/lld-opus.md:127`
  - `docs/collaboration-workflow/review-resolution-opus.md:62`
- **问题**：
  1. `lld-opus.md:127` 明确承诺“读不了的文件（不存在或没有权限）记成一处问题，脚本不会崩溃”，`review-resolution-opus.md:62` 也写“所有读文件的地方经同一个函数，读不了时记成问题，不崩溃”。但 `anchors(path)`（第 182 行）仍直接调用 `path.read_text(encoding="utf-8")`，未走 `read()` 也未捕获 `OSError`。当一个已存在但无读权限的 `.md` 文件（例如 `chmod 000` 的 `docs/00-workflow/collaboration-process-opus.md`，或同名 `*.md` 目录）被其他文档以 `#锚点` 链接时，`dest.exists()` 返回 `True`，`check_links()` 第 265 行调用 `anchors(dest)` 会直接抛出未捕获的 `PermissionError`（或 `IsADirectoryError`）导致脚本崩溃（已在只读内存测试中复现）。
  2. 此外，第 265 行 `cache.setdefault(dest, anchors(dest))` 会在每次命中锚点链接时先对 `anchors(dest)` 求值再传给 `setdefault()`，缓存并未实际跳过重复读文件；若简单把 `errors` 传进 `anchors()`，还会对同一不可读目标文件重复记录多条 `cannot read` 错误，并误报 `missing anchor`。
- **建议**：
  1. 将 `anchors()` 改为接收已读文本 `anchors(text: str) -> set[str]`，或在 `check_links()` 中先判 `if dest not in cache:`，未命中时统一通过 `read(dest, errors)` 读取（若 `dest == md` 可直接复用已读的 `text`），缓存类型改为 `dict[Path, set[str] | None]`；读取失败时缓存 `None` 且跳过该次 `missing anchor` 误报。
  2. 顺手在 `tdd-opus.md` 第 6 节补一条“无读权限（`chmod 000`）且被其他文档带 `#锚点` 链接的文件”反向验证用例，确认不崩溃且记成 `cannot read`。

### P3（低，建议项，不阻塞批准）

#### 1. TDD 第 6 节用例 17 与处理记录第 2 行的两处表述略微不精确
- **文件:行号**：
  - `docs/collaboration-workflow/tdd-opus.md:84`
  - `docs/collaboration-workflow/review-resolution-opus.md:62`
  - `tools/docs/check_workflow_docs.py:395-400`
- **问题**：
  1. `tdd-opus.md:84`（用例 17）写删掉流程文档时“每项检查都报‘cannot read’，不崩溃”。实际上五项检查里的 `templates` 不读取流程文档，输出为 `templates: ok`，只有读流程文档的四项（`links`、`flow chart in prose`、`flow chart in diagrams`、`retired rules`）会报 `cannot read`。
  2. `review-resolution-opus.md:62` 写“所有读文件的地方经同一个函数”，而 `check_templates()` 里的 `load()`（第 397 行）仍直接调用 `(ROOT / name).read_text(encoding="utf-8")`（已捕获 `(OSError, yaml.YAMLError)`，不会崩溃）。
- **建议**：在随 P2-1 修订时，将 `tdd-opus.md:84` 改为“读流程文档的四项检查都报‘cannot read’，不崩溃”；`load()` 可一并改为经 `read()` 读取（或调整 `review-resolution-opus.md:62` 表述）。

#### 2. AC-5 仍保留合并前表述且未补入“自查”小节
- **文件:行号**：`docs/collaboration-workflow/ac-opus.md:9`
- **问题**：本 PR 已把 `## 自查` 纳入 PR 模板必需小节，并在 `ac-opus.md:16` 写明 PR #8 已于 2026-12-21 合入 `main`、本节点完成；但 `ac-opus.md:9`（AC-5）的验收标准列举 PR 模板小节时仍只列了 8 项（不含“自查”），结果列也仍写“本地通过。模板合进 `main` 后才会出现在 GitHub 的 New issue 页面，届时再确认”。
- **建议**：后续或随本轮修改顺手在 AC-5 补上“自查”，并按实际 GitHub 页面确认情况更新结果列表述。

---

## 实际运行过的命令和结果

以下命令均在只读审阅克隆目录 `<review-root>`（`HEAD = b905857`）内执行，未修改仓库内任何文件：

1. **检查提交信息、基线与变更范围**
   - 命令：
     ```sh
     cd <review-root> && git rev-parse HEAD && git rev-parse origin/main && git log --oneline origin/main..HEAD && git diff --stat origin/main...b905857
     ```
   - 结果：
     - `HEAD` = `b905857d0b558f2bafd91b7fbbb511a9ddecddf7`
     - `origin/main` = `9c7940da19217ed1ec43fb1c6723137adab2d7e8`
     - `origin/main..HEAD` 共 1 条提交：`b905857 docs: record Owner confirmation of workflow rules and apply re-review suggestions-opus`（符合 `-opus` 后缀）
     - 共变更 11 个文件，`79 insertions(+), 25 deletions(-)`

2. **运行文档检查脚本**
   - 命令：
     ```sh
     cd <review-root> && python3 tools/docs/check_workflow_docs.py
     ```
   - 结果（退出码 `0`）：
     ```text
     links: ok
     flow chart in prose: ok
     flow chart in diagrams: ok
     retired rules: ok
     templates: ok
     chart texts checked: 132 in prose, 54 in diagrams; markdown files checked: 103
     ```

3. **Python 语法编译检查（缓存写入仓库外）**
   - 命令：
     ```sh
     cd <review-root> && PYTHONPYCACHEPREFIX=<pycache> python3 -m py_compile tools/docs/check_workflow_docs.py
     ```
   - 结果：退出码 `0`，无错误输出。

4. **全量检索过期口径与只读内存边界验证**
   - 命令：
     - `git grep` 检索全仓库流程/节点/ADR 文档中的“待确认 / 等 Owner / 尚未 / 八个 / 可以逐条删改 / 不同意哪条”等关键词；
     - `python3 -B -c` 仅在内存中模拟 `shown()`、`read()`、PR 模板缺失 `## 自查`、删除流程文档四项/五项输出、以及被带 `#锚点` 链接引用的 Markdown 触发 `PermissionError` 的行为，并执行 `git status --short` 确认工作区洁净。
   - 结果：
     - 流程与节点文档中无过期“待确认”表述残留；
     - 内存验证确认：删掉流程文档时 `templates` 返回 `[]`（即 `ok`）；当 `docs/00-workflow/collaboration-process-opus.md` 触发 `PermissionError` 时，`check_links([spec-opus.md])` 在 `anchors()` 第 182 行抛出未捕获的 `PermissionError` 崩溃；
     - `git status --short` 输出为空（`<review-root>` 无任何改动）。

— Gemini（-neon），审阅方一
