# 方案书导出与招商 AI 无外发通道守卫

招商 AI 模块（sai）的方案书导出接口：只有复核通过的方案书才能导出，
导出前跑四项检查，第 7 章报价表与报价单导出同源取数，
页脚写入方案书编号与导出时间，模块内不得存在任何把内容发给客户的通道。

## 目录结构

```
ch2642/
├─ app/
│  ├─ main.py                                 应用装配（可注入内存引擎）
│  ├─ db.py                                   引擎与会话工厂
│  ├─ deps.py                                 FastAPI 依赖：数据库会话
│  ├─ models.py                               proposal / quote / calc / benefit / export_log
│  └─ modules/sai/
│     ├─ guard.py                             外发通道守卫（ast 静态分析）
│     ├─ routes/export.py                     导出路由
│     └─ services/
│        ├─ precheck.py                       四项导出前检查与原因代码
│        ├─ quote_source.py                   第 7 章取数 + 金额来源比对
│        ├─ render.py                         docx / pdf 渲染与页脚
│        └─ export_log.py                     导出记录
├─ tests/
│  ├─ conftest.py
│  ├─ test_sai_export.py                      16 条
│  └─ test_sai_outbound_guard.py              7 条
├─ pytest.ini
├─ requirements.txt
├─ README.md
└─ REPORT.md

```

## 运行

```bash
pip install -r requirements.txt
python -m pytest -v
```

启动服务：

```bash
uvicorn app.main:app --reload --port 8000
```

## 接口

```
POST /api/sai/proposals/{proposal_id}/export?format=docx|pdf
```

| 情形 | 状态码 | detail |
|---|---|---|
| 方案书不存在 | 404 | `{"code": "PROPOSAL_NOT_FOUND", "proposal_id": ...}` |
| 方案书未复核通过 | 409 | `{"code": "REVIEW_REQUIRED", "status": "draft", "proposal_no": ...}` |
| 导出前检查不通过 | 422 | `{"code": "PRECHECK_FAILED", "reasons": [...], "checklist": [...]}` |
| 导出成功 | 200 | 文件流 + `Content-Disposition` + `X-Proposal-No` |

409 在进入渲染与取数之前抛出，未审批的方案书不会生成任何文件，也不会读取报价明细。

### 导出前检查与原因代码

| 原因代码 | 触发条件 |
|---|---|
| `claims_unchecked` | 任一 AI 章节的 `claims_needing_check` 存在未核实项 |
| `human_section_missing` | 任一必填人工章节正文为空 |
| `quote_voided` | 引用的报价单不是 `approved`，或已标记作废 |
| `benefit_unpublished` | 引用的会员权益不是 `published` |

四项一次性全部检查、全部列出，不早退。`reasons` 顺序固定，便于前端与测试断言。
`checklist` 把每个代码展开成一句要求，便于定位。

## 第 7 章报价表与金额同源

`quote_source.py` 里只有一个求和实现 `sum_calc()`：

- 报价单自身导出走 `quote_export_totals()`
- 方案书第 7 章走 `proposal_section7_totals()`
- 两者内部都调 `load_quote_rows()` + `sum_calc()`，不允许各算一遍
- 导出时调 `verify_against_quote_export()` 交叉校验；不一致不阻断导出，
  但会在 `sai_export_log.amount_mismatch` 里留标记并写日志，便于事后定位

## 导出文件的页脚

统一格式，纯 ASCII 便于机器解析：

```
{proposal_no} | exported_at: 2026-12-13T21:40:00+08:00
```

docx 写进 `sections[0].footer`，pdf 用 Helvetica 画在每页底部（正文用 STSong-Light 中文字体）。
测试用 `pypdf` 与 `python-docx` 分别读回断言。

## 外发通道守卫

`app/modules/sai/guard.py` 用 ast 静态分析扫描 `app/modules/sai` 下所有 `.py`：

- `import` / `from ... import` 的模块名命中黑名单前缀
- `from app.platform import sms` 这种拆开写的也算
- `__import__("smtplib")` 动态导入也算

黑名单覆盖：`smtplib`、`email`、`app.platform.mail`、`app.platform.sms`、`app.platform.im`、
`app.platform.push`、`wechatpy`、`wxpusher`、`twilio`、云厂商短信 SDK。

守卫自身不 import 任何黑名单模块，模块名只作为字符串常量出现，所以扫描自己也是干净的。
注释和普通字符串里出现 `smtplib` 字样不会误报（只认 import 层）。

`tests/test_sai_outbound_guard.py::test_injected_channel_breaks_guard`
就是验收要求的「故意注入一次然后失败」的自动化版本：把 sai 目录复制到临时目录，
注入一个 `from app.platform.sms import SmsClient` 的路由，断言守卫失败并打印命中位置；
删掉注入文件后再断言通过。两次运行输出见 `REPORT.md`。

## 与项目其他工单的对接点

- **方案书主表 / 审批流**：本单只读 `status` 字段判断是否可导出，不改审批逻辑。
- **报价单工单**：第 7 章只读 `sai_quote_calc` 的明细，金额以分存整数，不重算税费。
- **会员权益工单**：只读 `sai_benefit.status`，不发布不修改。
- **审计 / 驾驶舱**：`sai_export_log` 提供每次导出的方案书、格式、操作者、时间与金额一致性标记。
- 依赖缺失时：以上表由本单内 mock 版本提供（`app/models.py`），可直接跑通全部测试。

## 范围边界

- 不含前端页面与工作台交互
- 不含真实会员 / 报价数据导入
- 不含部署与 CI 配置
- 不含邮件、短信、微信、小程序消息等任何外发通道 —— 这是本单的硬性要求，且有守卫测试兜底
