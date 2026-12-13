# 验证报告

执行时间：2026-12-13
运行环境：Windows 11 / Python 3.13.13 / pytest 9.2.0 / FastAPI 0.139.2 / SQLAlchemy 2.0.50 /
python-docx 1.2.0 / reportlab / pypdf / httpx 0.28.1

---

## 一、完整测试输出

```
$ python -m pytest -v
============================= test session starts =============================
platform win32 -- Python 3.13.13, pytest-9.2.0, pluggy-1.7.0
rootdir: D:\...\ch2642
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.13.0, flet-0.86.4
collected 23 items

tests\test_sai_export.py ................                                [ 69%]
tests\test_sai_outbound_guard.py .......                                 [100%]

======================== 23 passed, 1 warning in 1.46s ========================
```

（唯一 warning 来自 anyio 插件的 pytest 10 弃用提示，与本单代码无关。）

---

## 二、验收标准 1：未审批方案书导出返回 409 REVIEW_REQUIRED

用例：`test_export_unapproved_returns_409`、`test_export_rejected_also_409`、
`test_export_missing_proposal_404`、`test_export_approved_returns_file`

实际响应体（draft 状态）：

```json
{"detail": {"code": "REVIEW_REQUIRED", "status": "draft", "proposal_no": "P-2026-001"}}
```

- 409 在渲染与取数之前抛出，未审批方案书不产生文件
- `rejected` 状态同样 409（不是 approved 的一律拦）
- 不存在返回 404 `PROPOSAL_NOT_FOUND`
- approved 且检查通过返回 200，`Content-Disposition: attachment; filename="P-2026-001.docx"`

---

## 三、验收标准 2：引用报价单作废后再导出返回 422，原因列表包含 quote_voided

用例：`test_quote_voided_returns_422`、`test_quote_not_approved_returns_422`、
`test_claims_unchecked_returns_422`、`test_human_section_missing_returns_422`、
`test_benefit_unpublished_returns_422`、`test_multiple_reasons_all_listed`

四项同时出问题时的实际响应：

```json
{
  "detail": {
    "code": "PRECHECK_FAILED",
    "reasons": ["claims_unchecked", "human_section_missing", "quote_voided", "benefit_unpublished"],
    "checklist": [
      {"code": "claims_unchecked", "requirement": "每个 AI 章节的 claims_needing_check 已全部核实"},
      {"code": "human_section_missing", "requirement": "必填人工章节已填写正文"},
      {"code": "quote_voided", "requirement": "引用的报价单仍为 approved 且未作废"},
      {"code": "benefit_unpublished", "requirement": "引用的会员权益仍为 published"}
    ]
  }
}
```

- 检查不早退：四个问题同时存在时全部列出，不是一个一个报
- `reasons` 顺序固定（`precheck.ORDERED_REASONS`），`test_precheck_codes_are_stable` 断言
- 只把报价单置为 `voided` 或 `draft`，都会命中 `quote_voided`

---

## 四、验收标准 3：外发守卫测试通过；注入短信客户端后该测试失败（两次运行结果）

用例：`test_injected_channel_breaks_guard`（把 sai 目录复制到临时目录后注入，不影响真实代码）

```
$ python -m pytest tests/test_sai_outbound_guard.py::test_injected_channel_breaks_guard -s -v
collected 1 item

tests\test_sai_outbound_guard.py [run 1] 注入后失败：
    routes\notify.py:2 -> app.platform.sms (from-import)
[run 2] 移除注入后通过，扫描 9 个文件
.
======================== 1 passed, 1 warning in 0.07s =========================
```

第一次运行：注入文件

```python
# 故意注入：把客户内容直接发短信，这种事不该出现在 sai 模块里
from app.platform.sms import SmsClient

def send_to_client(text: str) -> None:
    SmsClient().send(text)
```

守卫失败，命中位置 `routes\notify.py:2 -> app.platform.sms (from-import)`。

第二次运行：删除注入文件，守卫通过，扫描 9 个文件，0 处引用。

其它守卫用例：`smtplib` 直接 import 被拦、`from app.platform import mail` 拆开写被拦、
`__import__("smtplib")` 动态导入被拦、注释里出现 `smtplib` 字样不误报。

真实 sai 目录当前扫描结果：9 个文件，0 处外发通道引用。

---

## 五、验收标准 4：测试解析导出的 PDF，页脚含 proposal_no 与导出时间

用例：`test_pdf_footer_has_proposal_no_and_time`、`test_docx_footer_has_proposal_no_and_time`

页脚格式（纯 ASCII，便于解析）：

```
P-2026-001 | exported_at: 2026-12-13T21:40:00+08:00
```

- PDF：`pypdf.PdfReader` 提取全部页面文本，断言含 `P-2026-001` 且匹配
  `\d{4}-\d{2}-\d{2}T\d{2}:\d{2}`；正文用 STSong-Light 中文字体，页脚用 Helvetica 绘制
- DOCX：`python-docx` 读回 `sections[0].footer`，同样断言

---

## 六、附加验证：导出日志与金额同源

- `test_export_log_written`：连续导出 pdf + docx，`sai_export_log` 恰好 2 条，
  方案书编号一致，`amount_mismatch` 均为 false
- `test_amount_sources_are_same_origin`：第 7 章合计 200000 分（120000 + 80000），
  与报价单导出合计一致；明细顺序为「年度会籍费」「空间使用费」；
  `compare_amount_sources()` 返回 True

---

## 七、已知边界

1. 报价单「作废」在本单 mock 模型里用 `is_voided` 布尔 + `status` 双字段表达；
   接入客户真实工单时按其对「作废」的定义二选一，`precheck.quote_is_usable()` 一处改完即可。
2. 金额不一致（第 7 章合计 vs 报价单导出合计）不阻断导出，只记 `amount_mismatch` 标记与日志。
   理由是验收只定义了四个原因代码，不擅自扩充阻断码；如果需要硬拦截，加一行 raise 即可。
3. PDF 正文用 reportlab 内置 CID 字体 STSong-Light，不依赖本机字体文件；
   若客户要求嵌入自有字体，替换 `render.CN_FONT` 的注册方式即可。
4. 数据全为虚构（`tests/conftest.py` 里的 P-2026-001 / Q-2026-001），交付物中不含客户名称。
