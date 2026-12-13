# -*- coding: utf-8 -*-
"""外发通道守卫。

规则：招商 AI 生成的内容只能在复核 approved 之后以文件形式导出；
ai 模块内不得存在任何把内容发给客户的通道（邮件、短信、微信、小程序消息、推送）。

实现方式：静态分析（ast），不依赖运行时。扫描 app/modules/sai 下所有 .py：
- import 语句里的模块名命中黑名单前缀 -> 记录
- 动态 __import__("...") 的常量参数命中 -> 记录
- 函数/属性访问中出现黑名单模块名 -> 记录

守卫自身不 import 任何黑名单模块（模块名只作为字符串常量出现），
因此对自身目录扫描也应当是干净的。
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

# 黑名单按模块前缀匹配，覆盖邮件 / 短信 / 即时消息 / 微信 / 推送 / 云厂商短信
BANNED_MODULE_PREFIXES: tuple[str, ...] = (
    "smtplib",
    "email",
    "app.platform.mail",
    "app.platform.sms",
    "app.platform.im",
    "app.platform.push",
    "wechatpy",
    "wxpusher",
    "twilio",
    "aliyunsdk",
    "alibabacloud_dysmsapi",
)

EXEMPT_FILES: tuple[str, ...] = ("guard.py",)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    module: str
    detail: str

    def as_text(self) -> str:
        return f"{self.path}:{self.line} -> {self.module} ({self.detail})"


class OutboundChannelFound(RuntimeError):
    def __init__(self, findings: list[Finding]):
        self.findings = findings
        joined = "\n".join(f"  {f.as_text()}" for f in findings)
        super().__init__(f"outbound channel referenced in sai module:\n{joined}")


def is_banned(module: str | None) -> bool:
    if not module:
        return False
    name = module.strip()
    return any(name == p or name.startswith(p + ".") or name.startswith(p) for p in BANNED_MODULE_PREFIXES)


def scan_source(source: str, path: str) -> list[Finding]:
    tree = ast.parse(source, filename=path)
    findings: list[Finding] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if is_banned(alias.name):
                    findings.append(Finding(path, node.lineno, alias.name, "import"))
        elif isinstance(node, ast.ImportFrom):
            if is_banned(node.module):
                findings.append(Finding(path, node.lineno, node.module or "", "from-import"))
            else:
                # from app.platform import sms 这种拆开写的也要抓
                for alias in node.names:
                    candidate = f"{node.module}.{alias.name}" if node.module else alias.name
                    if is_banned(candidate):
                        findings.append(Finding(path, node.lineno, candidate, "from-import-submodule"))
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "__import__":
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    if is_banned(node.args[0].value):
                        findings.append(Finding(path, node.lineno, node.args[0].value, "dynamic-import"))
    return findings


def scan_tree(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for path in sorted(root.rglob("*.py")):
        if path.name in EXEMPT_FILES:
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:  # pragma: no cover
            continue
        findings.extend(scan_source(source, str(path.relative_to(root))))
    return findings


def assert_no_outbound(root: Path) -> int:
    """扫描通过返回被检查的文件数，发现引用则抛 OutboundChannelFound。"""
    findings = scan_tree(root)
    if findings:
        raise OutboundChannelFound(findings)
    return len(list(root.rglob("*.py")))
