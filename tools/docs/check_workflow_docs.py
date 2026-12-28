#!/usr/bin/env python3
"""Check the collaboration workflow docs (node docs/collaboration-workflow/).

Usage: python3 tools/docs/check_workflow_docs.py [--skip-yaml] [markdown files ...]

1. Relative links and #anchors in the given Markdown files resolve
   (default: every tracked *.md file). Percent-encoded paths and anchors are
   decoded first. A link that starts with / resolves from the repository root,
   as on GitHub; a link that resolves outside the repository fails. Review
   reports in docs/04-reviews/ are stored verbatim, and reviewers often write
   links from the repository root: there, a link that is not found next to the
   file, does not start with ./ or ../, and whose first segment is a top-level
   directory is also looked up from the repository root, with a warning,
   because GitHub does not resolve it that way. Warnings do not fail the run.
2. Every text of the Owner's flow chart (docs/00-workflow/collaboration-flow.webp)
   appears in the prose of the process doc: outside code blocks and diagrams.
3. The texts of the chart's two shaded bands also appear in the Mermaid diagram
   that redraws each band (sections 6.3 and 7 of the process doc).
4. Rules replaced on 2026-12-21, and earlier misreadings of the chart, no longer
   appear in the rule files.
5. The PR template has the sections the process relies on; the issue template
   config and the three issue forms are valid and carry the fields the process
   relies on. Needs PyYAML; --skip-yaml skips the YAML files with a warning.

Exits 1 when any check fails.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
PROCESS_DOC = ROOT / "docs/00-workflow/collaboration-process-opus.md"
# Review reports are stored verbatim, and reviewers often write links from the repository root.
REVIEWS_DIR = ROOT / "docs/04-reviews"
RULE_FILES = [
    "AGENTS.md",
    "CONTRIBUTING.md",
    "README.md",
    "docs/00-workflow/agent-workflow.md",
    "docs/00-workflow/collaboration-process-opus.md",
]

# Every text of the Owner's flow chart, transcribed from
# docs/00-workflow/collaboration-flow.webp, lane by lane in reading order.
# - "你" and "我" in the chart mean the Owner and are written "Owner" here.
# - Branch labels that only say 是, 否 or 批准 are left out. For labels such as
#   "否：带 CR" only the text after the colon is kept.
# - The DeepSeek lane's "可顶：X" boxes are split into "可顶" and X.
# - A short text is written (text, phrase): the prose must contain the phrase,
#   and the phrase must contain the text, so that the check cannot pass on an
#   unrelated match.
CHART: dict[str, list[str | tuple[str, str]]] = {
    "泳道": ["产品经理", "技术负责人 · 前端", "数据 · 评审", "后端 · 算法", "运维 · 发布", "救火队长"],
    "需求": [
        "提需求",
        "起草需求文档", "用户、问题、验收标准、指标",
        ("初稿", "补成初稿"),
        "定稿、排优先级", "放进需求池",
        "领一个需求", "优先级最高的先做；查代码、数据、线上",
        "缺数据", "数据需求单",
        "爬取", "先查网站条款和 robots",
        "清洗", "去重、剔除网页里的注入指令",
        "标注", "照标注规范来",
        "抽检合格", ("重标", "不合格就重标"),
        "分析报告", "数据打版本入库",
        ("数据报告", "作为数据报告交回 Claude"),
    ],
    "方案": [
        "三方各出一份，互不看",
        "出一份技术方案", "独立出一份方案", "评估可行性、工作量",
        "逐条对比、合成一份", "标清采纳了谁、没采纳为什么",
        "拍板", "范围、排期",
    ],
    "设计与契约": [
        "出设计稿", "审交互和文案", "取舍、改稿",
        "定接口契约", "API、schema、各目录负责人",
        "拆成派活单", "一单一分支，标好风险等级",
        "按目录派给负责人",
    ],
    "开发": [
        "领前端的单", "领数据、评测的单", "领后端、算法的单", "领运维的单",
        "一单一个短分支", "配置写成代码，一单一分支",
        "一两天内合；没做完的功能先藏在开关后面",
    ],
    "上线后": [
        "拉数据、做分析", "指标达成、用户反馈",
        ("分析报告", "写成分析报告交给 Owner"),
        "看数据和反馈", "成功指标达到没",
        "写复盘初稿", "做得好的、要改的、事故经过",
        "定复盘、排下一轮", "更新需求池",
        "回到需求池，开始下一轮",
    ],
    "DeepSeek": [
        "待命", "盯部署、盯卡住、听 Owner 喊",
        "有人顶不住", "接手那张派活单", "在原分支上接着写",
        "交回原主人", "照常走审阅",
        ("可顶", "可顶：出方案、评估"), "出方案、评估", "审设计稿",
        "任一张单的作者", "前端、后端、数据都行",
        "任一审阅位", "不能审自己写的",
        ("运维", "运维（高危操作同样要 Owner 批）"), "高危操作同样要 Owner 批",
    ],
}

# The chart's two shaded bands. The process doc also redraws each band as a
# Mermaid diagram: band title -> (heading of the section with the diagram, texts).
BANDS: dict[str, tuple[str, list[str | tuple[str, str]]]] = {
    "每张单都走这一套：谁写的谁开合并请求、谁合进 main": ("6.3 合并闭环", [
        "和 main 冲突", "作者 rebase 最新 main", "解完冲突再查一次",
        "作者开合并请求", "写清改了什么、怎么测的",
        "所有改动", "审阅方一", "每次都要",
        "高风险才加：接口、数据、权限、算法", "审阅方二", "高风险改动才加",
        "都批准了", "带 CR", "作者按 CR 改", "改完发回复查", "发回复查",
        "意见打架", "Claude 裁决分歧", "拿不准或是当事方，交给 Owner", "裁完回到这里",
        "自动检查（机器跑）", "代码规范", "单元测试", "契约测试", "安全扫描", "评测集回归",
        ("不过", "自动检查（机器跑）不过"), ("全绿", "全绿以后，作者合进 main"), "作者合进 main",
    ]),
    "合进 main 以后：预发、验收，再一路到上线；红框那一步要 Owner 批": ("7. 合进 main 以后", [
        "触发部署", "部署到预发", "跑冒烟测试",
        "高危操作", "改库、动防火墙、删数据", "手动批准",
        "上线前验收", "预发上自己用一遍",
        "验收过了", "改单子重做", "退回作者，重走审阅",
        "验收通过", "灰度发布", "功能开关先开给一小部分人",
        "盯监控", "错误率、延迟、花费",
        "指标正常", "关开关或回滚", "定位出问题的单", "交回作者修，重走审阅",
        "全量发布", "开关全部打开",
        ("已上线", "已上线以后，Claude 核实线上"), "核实线上", "收发布报告",
    ]),
}

# Rules that the 2026-12-21 workflow replaced, and misreadings of the chart
# that the first review round (docs/04-reviews/collaboration-workflow-review-neon.md) found.
RETIRED_PHRASES = [
    "每次合并 `main` 都是一个开发节点",
    "每次合并 main 都是一个开发节点",
    "是否开 PR、何时合并由 Owner 决定",
    "不主动对已推送分支执行",
    "多 Agent 草案分支 → 拍板合并 → 实现落地",
    "拿不准就是重大事务",
    "拿不准交 Owner",
    "解完冲突再测一次",
    "盯卡住的单",
    "接手那张单",
    "并同步 `contracts/openapi/` 快照",
    "API 写进 `contracts/openapi/`",
    # Replaced on 2026-12-25 by native reviews from the role GitHub Apps (ADR 0024).
    "没法点 Approve",
    "审阅以 PR 评论为准",
    "以这条评论为准",
    # Replaced on 2026-12-27 by a fresh manual run and merge_check.py before every merge (node LLD 7.7).
    "读取时间晚于 PR 和派活单的最后一次改动",
    "读取时间晚于本 PR 和派活单的最后一次改动",
    "拿不准就对 `main` 手动运行",
    "拿不准就在 Actions 页对 `main` 手动运行",
    # Replaced on 2026-12-27 (round six) by running merge_check.py from a trusted copy
    # and a single bound of three manual runs (node LLD 5 and 7.7).
    "连着几次都过期",
    "跑完用只读的 `tools/github/merge_check.py`",
    "用 `tools/github/merge_check.py` 核对",
    "- [ ] commit 信息里没有 Closes",
    # Replaced on 2026-12-28 (round seven) by counting the first manual run in the
    # bound of three and by naming the trusted copy (node LLD 5 and 7.7).
    "重来三次",
    "只从干净的 `main` 副本运行",
    # Replaced on 2026-12-28 (round eight) by pointing to the cases of node LLD 7.7
    # step 5: wait and rerun the script, rerun the workflow, or hand over to the Owner.
    "运行没成功就不合并",
    "没得到“可以合并”的重新手动运行",
]

PR_TEMPLATE = ".github/pull_request_template.md"
PR_TEMPLATE_HEADINGS = [
    "## 关联", "## 改了什么", "## 怎么测的", "## 风险等级", "## 高危操作",
    "## 功能开关", "## 节点文档", "## 审阅", "## 自查",
]
ISSUE_CONFIG = ".github/ISSUE_TEMPLATE/config.yml"
ISSUE_FORMS = {  # form -> (title prefix, ids of the fields the process relies on)
    ".github/ISSUE_TEMPLATE/1-requirement.yml": (
        "[需求]", ["ask", "users", "problem", "acceptance", "metrics"]),
    ".github/ISSUE_TEMPLATE/2-data-request.yml": (
        "[数据]", ["requirement", "need", "sources", "annotation", "spot-check", "delivery", "compliance"]),
    ".github/ISSUE_TEMPLATE/3-work-ticket.yml": (
        "[单]", ["requirement", "owner", "paths", "task", "done", "risk", "risk-areas",
                 "dangerous", "flag", "branch", "depends"]),
}
FORM_TYPES = {"markdown", "textarea", "input", "dropdown", "checkboxes"}

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)\s*([\w-]*)")
FENCED_BLOCK = re.compile(r"^\s*(```|~~~).*?^\s*\1[^\n]*$", re.S | re.M)


def slug(text: str) -> str:
    """GitHub-style heading anchor."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text.lower())
    return text.replace(" ", "-")


def anchors(text: str) -> set[str]:
    """Heading anchors of a Markdown text, numbered the way GitHub numbers repeats."""
    seen: dict[str, int] = {}
    found: set[str] = set()
    in_fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        match = None if in_fence else HEADING.match(line)
        if match:
            base = slug(match.group(2))
            count = seen.get(base, 0)
            seen[base] = count + 1
            found.add(base if count == 0 else f"{base}-{count}")
    return found


def strip_code(text: str) -> str:
    """Drop fenced blocks and inline code."""
    return re.sub(r"`[^`\n]*`", "", FENCED_BLOCK.sub("", text))


def prose(text: str) -> str:
    """The text a reader sees outside fenced blocks: link text kept, ` and ** marks dropped."""
    text = FENCED_BLOCK.sub("", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return text.replace("`", "").replace("**", "")


def mermaid_sections(text: str) -> dict[str, str]:
    """Mermaid code of a Markdown file, grouped by the heading it sits under."""
    found: dict[str, str] = {}
    heading, fence, lang, lines = "", "", "", []
    for line in text.splitlines():
        if fence:
            if line.strip().startswith(fence):
                if lang == "mermaid":
                    found[heading] = found.get(heading, "") + "\n".join(lines) + "\n"
                fence = ""
            else:
                lines.append(line)
            continue
        opening = FENCE.match(line)
        if opening:
            fence, lang, lines = opening.group(1), opening.group(2), []
        elif match := HEADING.match(line):
            heading = match.group(2)
    return found


def shown(path: Path) -> str:
    """Path relative to the repository root, or as given when it lies outside."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def read(path: Path, errors: list[str]) -> str | None:
    """File text, or None after recording why it could not be read."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"cannot read {shown(path)}: {getattr(exc, 'strerror', None) or exc}")
        return None


def pairs(entries: list[str | tuple[str, str]]) -> list[tuple[str, str]]:
    return [(e, e) if isinstance(e, str) else e for e in entries]


def top_level_dirs() -> set[str]:
    return {entry.name for entry in ROOT.iterdir() if entry.is_dir() and entry.name != ".git"}


def resolve_link(md: Path, path_part: str, roots: set[str]) -> tuple[Path, bool]:
    """Where a link's path points, and whether only the review-archive fallback found it."""
    if not path_part:
        return md, False
    if path_part.startswith("/"):
        return (ROOT / path_part.lstrip("/")).resolve(), False
    dest = (md.parent / path_part).resolve()
    if dest.exists() or REVIEWS_DIR not in md.parents or path_part.startswith(("./", "../")):
        return dest, False
    if path_part.split("/", 1)[0] in roots:
        alt = (ROOT / path_part).resolve()
        if alt.exists():
            return alt, True
    return dest, False


def check_links(files: list[Path], warnings: list[str]) -> list[str]:
    errors: list[str] = []
    roots = top_level_dirs()
    texts: dict[Path, str | None] = {}
    known: dict[Path, set[str] | None] = {}

    def text_of(path: Path) -> str | None:
        """Read each file once, so an unreadable one is reported once."""
        if path not in texts:
            texts[path] = read(path, errors)
        return texts[path]

    def anchors_of(path: Path) -> set[str] | None:
        if path not in known:
            text = text_of(path)
            known[path] = None if text is None else anchors(text)
        return known[path]

    for md in files:
        text = text_of(md)
        if text is None:
            continue
        for match in LINK.finditer(strip_code(text)):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            path_part, _, anchor = target.partition("#")
            path_part, anchor = unquote(path_part), unquote(anchor)
            dest, from_root = resolve_link(md, path_part, roots)
            where = f"{shown(md)} -> {target}"
            if not dest.is_relative_to(ROOT):
                errors.append(f"outside repository: {where}")
                continue
            if not dest.exists():
                errors.append(f"missing file: {where}")
                continue
            if from_root:
                warnings.append(f"found only from the repository root, broken on GitHub: {where}")
            if anchor and dest.suffix == ".md":
                found = anchors_of(dest)
                if found is not None and anchor.lower() not in found:
                    errors.append(f"missing anchor: {where}")
    return errors


def chart_entries() -> list[tuple[str, str]]:
    entries = [e for group in CHART.values() for e in group]
    for title, (_, group) in BANDS.items():
        entries += [title, *group]
    return pairs(entries)


def check_flow_prose() -> list[str]:
    errors: list[str] = []
    text = read(PROCESS_DOC, errors)
    if text is None:
        return errors
    seen = prose(text)
    for text, phrase in chart_entries():
        if text not in phrase:
            errors.append(f"bad entry in CHART/BANDS: {phrase!r} does not contain {text!r}")
        elif phrase not in seen:
            errors.append(f"not in the prose of the process doc: {phrase}")
    return errors


def check_flow_diagrams() -> list[str]:
    errors: list[str] = []
    text = read(PROCESS_DOC, errors)
    if text is None:
        return errors
    sections = mermaid_sections(text)
    for prefix, group in BANDS.values():
        code = "".join(c for heading, c in sections.items() if heading.startswith(prefix))
        code = re.sub(r"<br\s*/?>", "", code)  # a line break inside a label is not text
        if not code:
            errors.append(f"no Mermaid diagram under the heading {prefix!r}")
            continue
        errors += [f"not in the {prefix} diagram: {text}" for text, _ in pairs(group) if text not in code]
    return errors


def check_retired() -> list[str]:
    errors = []
    for name in [*RULE_FILES, PR_TEMPLATE]:
        text = read(ROOT / name, errors)
        if text is not None:
            errors += [f"retired rule still in {name}: {p}" for p in RETIRED_PHRASES if p in text]
    return errors


def nonblank(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def check_form(name: str, form: object, title: str, ids: list[str]) -> list[str]:
    """Structure GitHub requires of an issue form, plus the fields the process uses."""
    if not isinstance(form, dict):
        return [f"{name}: top level is not a mapping"]
    errors = [f"{name}: missing or empty {key}" for key in ("name", "description") if not nonblank(form.get(key))]
    if not str(form.get("title", "")).startswith(title):
        errors.append(f"{name}: title should start with {title}")
    body = form.get("body")
    if not isinstance(body, list) or not body:
        return errors + [f"{name}: body must be a non-empty list"]
    present: list[str] = []
    for index, item in enumerate(body):
        where = f"{name}: body[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where} is not a mapping")
            continue
        kind, attrs = item.get("type"), item.get("attributes")
        if kind not in FORM_TYPES:
            errors.append(f"{where}: unknown type {kind!r}")
            continue
        if not isinstance(attrs, dict):
            errors.append(f"{where}: missing attributes")
            continue
        if kind == "markdown":
            if not nonblank(attrs.get("value")):
                errors.append(f"{where}: markdown needs attributes.value")
            continue
        if not nonblank(attrs.get("label")):
            errors.append(f"{where}: missing attributes.label")
        if "id" in item:
            field = item["id"]
            if not isinstance(field, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", field):
                errors.append(f"{where}: bad id {field!r}")
            elif field in present:
                errors.append(f"{where}: duplicate id {field}")
            else:
                present.append(field)
        options = attrs.get("options")
        if kind == "dropdown" and not (
            isinstance(options, list) and options and all(nonblank(o) for o in options)
        ):
            errors.append(f"{where}: dropdown needs a list of options")
        if kind == "checkboxes" and not (
            isinstance(options, list) and options
            and all(isinstance(o, dict) and nonblank(o.get("label")) for o in options)
        ):
            errors.append(f"{where}: checkboxes need options with a label each")
    errors += [f"{name}: missing field {i}" for i in ids if i not in present]
    return errors


def check_config(name: str, config: object) -> list[str]:
    if not isinstance(config, dict):
        return [f"{name}: top level is not a mapping"]
    errors = [f"{name}: unknown key {key}" for key in config if key not in ("blank_issues_enabled", "contact_links")]
    if not isinstance(config.get("blank_issues_enabled", True), bool):
        errors.append(f"{name}: blank_issues_enabled must be true or false")
    links = config.get("contact_links", [])
    if not isinstance(links, list) or not all(
        isinstance(link, dict) and all(nonblank(link.get(k)) for k in ("name", "url", "about")) for link in links
    ):
        errors.append(f"{name}: each contact_links entry needs name, url and about")
    return errors


def check_templates(skip_yaml: bool) -> list[str]:
    errors: list[str] = []
    pr = read(ROOT / PR_TEMPLATE, errors)
    if pr is not None:
        errors += [f"PR template lacks {h}" for h in PR_TEMPLATE_HEADINGS if h not in pr]
    if skip_yaml:
        print("warning: --skip-yaml given, issue template config and forms not checked")
        return errors
    try:
        import yaml
    except ImportError:
        return errors + ["PyYAML is not installed: pip install pyyaml, or pass --skip-yaml"]

    def load(name: str) -> tuple[bool, object]:
        """(True, YAML) once read and parsed; (False, None) after recording why not."""
        text = read(ROOT / name, errors)
        if text is None:
            return False, None
        try:
            return True, yaml.safe_load(text)
        except yaml.YAMLError as exc:
            first = next(iter(str(exc).splitlines()), type(exc).__name__)
            errors.append(f"{name}: cannot parse: {first}")
            return False, None

    loaded, config = load(ISSUE_CONFIG)
    if loaded:
        errors += check_config(ISSUE_CONFIG, config)
    for name, (title, ids) in ISSUE_FORMS.items():
        loaded, form = load(name)
        if loaded:
            errors += check_form(name, form, title, ids)
    return errors


def tracked_markdown() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return [ROOT / name for name in out.split("\0") if name]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-yaml", action="store_true", help="do not parse the issue templates")
    parser.add_argument("files", nargs="*", help="Markdown files to link-check (default: all tracked)")
    args = parser.parse_args(argv)
    files = [Path(f).resolve() for f in args.files] or tracked_markdown()
    warnings: list[str] = []
    checks = {
        "links": check_links(files, warnings),
        "flow chart in prose": check_flow_prose(),
        "flow chart in diagrams": check_flow_diagrams(),
        "retired rules": check_retired(),
        "templates": check_templates(args.skip_yaml),
    }
    failed = False
    for name, errors in checks.items():
        print(f"{name}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
        for error in errors:
            print(f"  {error}")
        failed |= bool(errors)
        if name == "links":
            for warning in warnings:
                print(f"  warning: {warning}")
    in_bands = sum(len(group) for _, group in BANDS.values())
    print(
        f"chart texts checked: {len(chart_entries())} in prose, {in_bands} in diagrams; "
        f"markdown files checked: {len(files)}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
