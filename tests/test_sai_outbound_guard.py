# -*- coding: utf-8 -*-
"""外发通道守卫。

验收要求：守卫测试通过；在任一 sai 路由中引用短信客户端后该测试必须失败。
下面 test_injected_channel_breaks_guard 就是那次「故意注入 -> 失败 -> 移除 -> 恢复」的自动化版本。
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.modules.sai import guard


def test_sai_tree_is_clean(sai_dir):
    checked = guard.assert_no_outbound(sai_dir)
    assert checked >= 5, f"扫描文件数异常: {checked}"


def test_guard_detects_sms_client_import(tmp_path):
    bad = tmp_path / "bad_route.py"
    bad.write_text(
        "# 故意注入\nfrom app.platform.sms import SmsClient\n",
        encoding="utf-8",
    )
    with pytest.raises(guard.OutboundChannelFound) as excinfo:
        guard.assert_no_outbound(tmp_path)

    findings = excinfo.value.findings
    assert len(findings) == 1
    assert findings[0].module == "app.platform.sms"
    assert findings[0].line == 2
    assert "bad_route.py" in str(findings[0].path)


def test_guard_detects_smtplib(tmp_path):
    (tmp_path / "m.py").write_text("import smtplib\n", encoding="utf-8")
    with pytest.raises(guard.OutboundChannelFound):
        guard.assert_no_outbound(tmp_path)


def test_guard_detects_from_package_submodule(tmp_path):
    (tmp_path / "m.py").write_text("from app.platform import mail\n", encoding="utf-8")
    with pytest.raises(guard.OutboundChannelFound) as excinfo:
        guard.assert_no_outbound(tmp_path)
    assert excinfo.value.findings[0].module == "app.platform.mail"


def test_guard_detects_dynamic_import(tmp_path):
    (tmp_path / "m.py").write_text('mod = __import__("smtplib")\n', encoding="utf-8")
    with pytest.raises(guard.OutboundChannelFound) as excinfo:
        guard.assert_no_outbound(tmp_path)
    assert excinfo.value.findings[0].detail == "dynamic-import"


def test_injected_channel_breaks_guard(sai_dir, tmp_path):
    """第一次运行：注入短信客户端引用 -> 校验失败。
    第二次运行：移除注入 -> 校验通过。
    """
    work = tmp_path / "sai_copy"
    shutil.copytree(sai_dir, work)

    injected = work / "routes" / "notify.py"
    injected.write_text(
        "# 故意注入：把客户内容直接发短信，这种事不该出现在 sai 模块里\n"
        "from app.platform.sms import SmsClient\n\n"
        "def send_to_client(text: str) -> None:\n"
        "    SmsClient().send(text)\n",
        encoding="utf-8",
    )

    first = None
    try:
        guard.assert_no_outbound(work)
    except guard.OutboundChannelFound as excinfo:
        first = excinfo
    assert first is not None, "注入后守卫没有失败，守卫失效"
    assert any(f.module == "app.platform.sms" for f in first.findings)
    print("[run 1] 注入后失败：")
    for finding in first.findings:
        print("   ", finding.as_text())

    injected.unlink()
    checked = guard.assert_no_outbound(work)
    print(f"[run 2] 移除注入后通过，扫描 {checked} 个文件")
    assert checked >= 5


def test_guard_ignores_unrelated_text(sai_dir, tmp_path):
    """注释里出现 "smtplib" 字样不应误报（只认 import 层面的引用）。"""
    work = tmp_path / "sai_copy"
    shutil.copytree(sai_dir, work)
    (work / "routes" / "note.py").write_text(
        '# 这个模块不发送任何东西，也不会 import smtplib\nX = "smtplib"\n',
        encoding="utf-8",
    )
    assert guard.assert_no_outbound(work) >= 5
