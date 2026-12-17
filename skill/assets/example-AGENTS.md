# AGENTS.md

## 项目

支付回调服务：接收第三方回调、验签、落库、对账。

- 语言/工具链：Python 3.11 / 无构建工具
- 主入口：app/main.py
- 构建产物：无（容器部署）

## 命令

| 用途 | 命令 | 说明 |
|---|---|---|
| 编译 | `python -m compileall app` | 失败即停 |
| 测试 | `pytest -q` | 需先 `docker compose up -d db` |
| 运行 | `python -m app.main` | 端口 8080 |
| 规则层自测 | `python agent/hook/selftest.py` | 改规则层后必跑 |
| 接线检查 | `python agent/hook/doctor.py` | 确认 hook 被宿主调用 |
| 审计统计 | `python agent/hook/doctor.py --stats` | 放行/拒绝/按规则计数 |
| 文档回归 | `python agent/docs/selftest_docs.py` | 改文档工具或规则后必跑 |
| 文档校验 | `python agent/docs/ai_doc.py check` | 改文档资产后必跑；`--verify` 人工终端/CI；回溯用 `--read-only brief` |
| 知识库校验 | `python scripts/check_knowledge.py --target .` | 改知识库条目/索引后必跑 |

## 模块

| 路径 | 职责 |
|---|---|
| `app/` | HTTP 入口、回调处理与对账任务 |
| `tests/` | 单元与集成测试；回调用例在 `tests/test_callback.py` |

## 非常规约定

- 回调验签必须走 `crypto.verify(body, sig)`，不允许各 handler 各写一遍。
- 金额一律 `Decimal`，禁止 float。
- 对外返回体统一走 `app.resp.ok/err`，禁止手拼 dict。
- 永远不要修改 agent-kit 模型/框架本身（`agent/hook/*`、`agent/docs/ai_doc.py`、`selftest_docs.py`、`schema.sql`、模板等）；只能使用上游同步版本。发现框架缺陷记 `agent/docs` 待办等上游修复；项目侧只改 `agent/docs` 数据条目与 `agent/knowledge` 内容。

## 场景入口

> 触发条件 → 先读哪份文档或索引；没有匹配就跳过，不硬套。

| 触发 | 先读 |
|---|---|
| 改动回调验签、金额处理或对账逻辑 | `agent/docs/export/` 相关规范；先 `ai_doc.py --read-only search 回调` |
| 改动对外协议或数据库迁移 | `agent/docs` 对应规范条目：`ai_doc.py --read-only search 协议` |

## 代码风格

- 函数名小写加下划线，类名大驼峰；模块内私有函数以 `_` 开头。

```python
# ✅ 好：先转 Decimal，返回统一响应体
@handler.route("/callback")
def handle_callback(req):
    body = req.read()
    if not crypto.verify(body, req.headers["X-Signature"]):
        return app.resp.err("bad signature", 401)
    amount = Decimal(req.json["amount"])
    repo.save(body, amount)
    return app.resp.ok({"status": "ok"})
```

## 验证

- 改代码：跑 `python -m compileall app`，失败不得声称完成。
- 有测试：跑 `pytest -q`；改动回调逻辑跑 `pytest tests/test_callback.py`。
- 改文档资产：跑 `python agent/docs/ai_doc.py check`（`--verify` 由人工终端/CI 执行），不通过不得声称完成。
- 需要运行才能确认的行为：写明执行了什么、看到什么。
- 长时进程在任务结束或目的达成时关闭，关闭后复核并报告结果。
- 收尾三问（按内容性质，与是否改代码/是否 build/是否 plan 无关）：事实/决策/规范→`agent/docs`（`ai_doc.py`，禁手写编号；改后 dump/export/check）；可复用经验/技法/踩坑（含外部教程/调研）→`agent/knowledge/<库>/` 并同步 `00-索引.md`，先读目标库索引与目录；未完成→`ai_doc.py new --kind todo`。无则各项写「无」；plan 不能落盘写「待写入 <目标>（需 do 授权）」；仍在讨论写「讨论中/待定」。
- 收尾回执三行（禁只写无需沉淀）：docs：无 / D-xxx（已落盘|待写入）；knowledge：无 / <库>#主题（已落盘|待写入）；todo：无 / T-xxx（已落盘|待写入）；未建章节或未分编号写主题，落盘后回填。

## 边界

- ✅ 可做：改 `app/` 业务代码与 `tests/` 测试。
- ⚠️ 先问：改 `pyproject.toml`/依赖、改数据库表结构或迁移、改对外回调协议、改 `agent/docs` 结构、批量重构；删除、发布等不可逆动作先确认再执行。
- 🚫 不做：手改生成物或构建目录 `dist/`；提交密钥与本地数据库。

## 提交

- 不主动 `commit` / `push`；用户明确要求才提交。

## 文档

- 真源为 `agent/docs`，用 `ai_doc.py` 读写：`search 关键词`、`get D-001 --format md`、`new` 分配编号（禁止手写）、`edit` 改已有正文（新建章节加 `--create`）、`set --status` 改状态；新会话/换模型先跑 `ai_doc.py --read-only brief`（`export/00-索引.md` 也可直接读）。
- plan 模式下必须加 `--read-only` 且写在子命令前：`ai_doc.py --read-only search 关键词`（`get/list/graph/check` 同理）；普通模式会建库/写库，只在 build 授权轮可用。
- 定型结论写回 `agent/docs`；提交前跑 `ai_doc.py dump` 与 `ai_doc.py export`。
- `docs.db` 不入库；换环境或删库后先 `ai_doc.py load --in agent/docs/docs.dump.sql` 重建。

## 知识库

- 通用/可复用原则库在 `agent/knowledge/<库名>/`；项目事实、决策、规范在 `agent/docs/`，两者不混放。
- 使用前先读该库的 `00-使用说明.md` 与 `00-索引.md`，先列出 3–8 条候选编号再读条目，不通读全量。
- 与项目规范冲突时项目规范优先；新增或修改条目必须同步更新该库的 `00-索引.md`；只有跨项目可复用原则才回写模板/references。

## 未覆盖情形

- 规则未覆盖、存在歧义或被拒时：先停下提问或给出方案，不得换写法绕过或自行扩大授权；接到需求先复述理解与边界，确认后再动手。换工具、换语言、包进脚本、改走 HTTP/urllib 重试同类操作都算绕过。
- 宿主未触发 hook 的删除工具（如 Trae 的 `DeleteFile`）不受保护：删除只走 Shell 显式点名具体文件（可多个，禁目录/通配/递归）；规则层说明见 `agent/hook/README.md`。
