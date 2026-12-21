#!/usr/bin/env python3
"""Check the collaboration workflow docs (node docs/collaboration-workflow/).

Usage: python3 tools/docs/check_workflow_docs.py [markdown files ...]

1. Relative links and #anchors in the given Markdown files resolve
   (default: every tracked *.md file).
2. Every box, decision and labelled edge of the Owner's flow chart
   (docs/00-workflow/collaboration-flow.webp) appears in the process doc.
3. Rules replaced on 2026-12-21 no longer appear in the rule files.
4. The GitHub issue forms parse and carry the fields the process relies on
   (skipped with a warning when PyYAML is not installed).

Exits 1 when any check fails. Standard library only, apart from optional PyYAML.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROCESS_DOC = ROOT / "docs/00-workflow/collaboration-process-opus.md"
RULE_FILES = [
    "AGENTS.md",
    "CONTRIBUTING.md",
    "README.md",
    "docs/00-workflow/agent-workflow.md",
]

# One phrase per element of the flow chart, in reading order.
FLOW_PHRASES = [
    "提需求", "起草需求文档", "用户、问题、验收标准", "初稿", "定稿、排优先级", "放进需求池",
    "领一个需求", "优先级最高的先做", "查代码、数据、线上", "缺数据", "数据需求单",
    "爬取", "条款和 robots", "清洗", "注入指令", "标注", "标注规范", "抽检", "重标",
    "分析报告", "数据打版本入库", "数据报告",
    "待命", "盯部署、盯卡住的单、听 Owner 喊", "有人顶不住", "接手那张单", "在原分支上接着写",
    "交回原主人", "照常走审阅",
    "三方各出一份，互不看", "技术方案", "独立出一份方案", "可行性和工作量",
    "逐条对比、合成一份", "标清采纳了谁、没采纳为什么", "拍板", "范围、排期",
    "出设计稿", "审交互和文案", "取舍、改稿", "定接口契约", "API、schema、各目录负责人",
    "拆成派活单", "一单一分支，标好风险等级", "审设计稿",
    "按目录派给负责人", "领前端的单", "领数据、评测的单", "领后端、算法的单", "领运维的单",
    "配置写成代码", "任何一张单的作者", "一两天内合", "藏在开关后面",
    "和 main 冲突", "rebase 最新 main", "解完冲突再测一次", "作者开合并请求",
    "写清改了什么、怎么测的", "所有改动", "审阅方一", "每次都要",
    "高风险才加：接口、数据、权限、算法", "审阅方二", "都批准了", "带 CR", "作者按 CR 改",
    "改完发回复查", "意见打架", "Claude 裁决分歧", "拿不准就是重大事务", "裁完回到这里",
    "自动检查（机器跑）", "代码规范", "单元测试", "契约测试", "安全扫描", "评测集回归",
    "不过", "全绿", "作者合进 main", "不能审自己写的",
    "触发部署", "部署到预发", "跑冒烟测试", "高危操作", "改库、动防火墙、删数据",
    "Owner 手动批准", "上线前验收", "预发上自己用一遍", "验收过了", "改单子重做",
    "退回作者，重走审阅", "灰度发布", "功能开关先开给一小部分人", "盯监控",
    "错误率、延迟、花费", "指标正常", "关开关或回滚", "定位出问题的单", "交回作者修，重走审阅",
    "全量发布", "开关全部打开", "已上线", "核实线上", "收发布报告", "高危操作照样要 Owner 批",
    "拉数据、做分析", "用户反馈", "看数据和反馈", "成功指标达到没有", "写复盘初稿",
    "做得好的、要改的、事故经过", "定复盘、排下一轮", "更新需求池", "开始下一轮",
]

# Rules that the 2026-12-21 workflow replaced.
RETIRED_PHRASES = [
    "每次合并 `main` 都是一个开发节点",
    "每次合并 main 都是一个开发节点",
    "是否开 PR、何时合并由 Owner 决定",
    "不主动对已推送分支执行",
    "多 Agent 草案分支 → 拍板合并 → 实现落地",
]

ISSUE_FORMS = {
    ".github/ISSUE_TEMPLATE/1-requirement.yml": ["users", "problem", "acceptance", "metrics", "priority"],
    ".github/ISSUE_TEMPLATE/2-data-request.yml": ["requirement", "sources", "spot-check", "compliance"],
    ".github/ISSUE_TEMPLATE/3-work-ticket.yml": ["requirement", "owner", "risk", "dangerous", "flag", "branch"],
}
PR_TEMPLATE_HEADINGS = ["## 改了什么", "## 怎么测的", "## 风险等级", "## 高危操作", "## 审阅"]

LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|!\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def slug(text: str) -> str:
    """GitHub-style heading anchor."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text.lower())
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    found: set[str] = set()
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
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
    text = re.sub(r"^\s*(```|~~~).*?^\s*\1", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def check_links(files: list[Path]) -> list[str]:
    errors = []
    cache: dict[Path, set[str]] = {}
    for md in files:
        for match in LINK.finditer(strip_code(md.read_text(encoding="utf-8"))):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            path_part, _, anchor = target.partition("#")
            dest = (md.parent / path_part).resolve() if path_part else md
            where = f"{md.relative_to(ROOT)} -> {target}"
            if not dest.exists():
                errors.append(f"missing file: {where}")
                continue
            if anchor and dest.suffix == ".md":
                known = cache.setdefault(dest, anchors(dest))
                if anchor.lower() not in known:
                    errors.append(f"missing anchor: {where}")
    return errors


def check_flow() -> list[str]:
    text = PROCESS_DOC.read_text(encoding="utf-8")
    return [f"flow element not in process doc: {p}" for p in FLOW_PHRASES if p not in text]


def check_retired() -> list[str]:
    errors = []
    for name in RULE_FILES:
        text = (ROOT / name).read_text(encoding="utf-8")
        errors += [f"retired rule still in {name}: {p}" for p in RETIRED_PHRASES if p in text]
    return errors


def check_templates() -> list[str]:
    errors = []
    pr = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
    errors += [f"PR template lacks {h}" for h in PR_TEMPLATE_HEADINGS if h not in pr]
    try:
        import yaml
    except ImportError:
        print("warning: PyYAML not installed, issue forms not parsed")
        return errors
    for name, ids in ISSUE_FORMS.items():
        form = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
        for key in ("name", "description", "body"):
            if key not in form:
                errors.append(f"{name}: missing top-level {key}")
        present = {item.get("id") for item in form.get("body", [])}
        errors += [f"{name}: missing field {i}" for i in ids if i not in present]
    return errors


def main(argv: list[str]) -> int:
    if argv:
        files = [Path(a).resolve() for a in argv]
    else:
        tracked = subprocess.run(
            ["git", "ls-files", "*.md"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.split()
        files = [ROOT / f for f in tracked]
    checks = {
        "links": check_links(files),
        "flow chart coverage": check_flow(),
        "retired rules": check_retired(),
        "templates": check_templates(),
    }
    failed = False
    for name, errors in checks.items():
        print(f"{name}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
        for error in errors:
            print(f"  {error}")
        failed |= bool(errors)
    print(f"flow elements checked: {len(FLOW_PHRASES)}; markdown files checked: {len(files)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
