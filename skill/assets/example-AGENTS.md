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
| 知识库校验 | `py -3 "../agent-kit-skill/scripts/check_knowledge.py" --target .` | 改知识库条目/索引后必跑（产物目录按实际路径替换） |

## 模块

| 路径 | 职责 |
|---|---|
| `app/` | HTTP 入口、回调处理与对账任务 |
| `tests/` | 单元与集成测试；回调用例在 `tests/test_callback.py` |

## 非常规约定

- 回调验签必须走 `crypto.verify(body, sig)`，不允许各 handler 各写一遍。
- 金额一律 `Decimal`，禁止 float。
- 对外返回体统一走 `app.resp.ok/err`，禁止手拼 dict。
- 永远不要修改 agent-kit 模型/框架本身（`agent/hook/*`、`agent/docs/ai_doc.py`、`selftest_docs.py`、`schema.sql`、模板等）；只能使用上游同步版本。发现框架缺陷记 `agent/docs` 待办等上游修复（只读/反馈轮不能落盘时记入挂起账本并写「待写入 todo（需 do 授权）」，下次授权轮或反馈结束前补建/关闭）；项目侧只改 `agent/docs` 数据条目与 `agent/knowledge` 内容。

## 场景入口

> 触发条件 → 先读哪份文档或索引。触发必须可判定（路径/模块/文件类型/动作如提交或交付前）；命中即先读索引并列出 3–8 条候选（每次命中都列，后续轮/小改同样）；确无匹配要明说依据，不得静默跳过。机器可读触发清单（仅提示，不强制拦截）以 `agent/knowledge/triggers.json` 为准（多语言按路径/文件类型路由；`actions` 需自查，不自动判定）。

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
- 有测试：跑 `pytest -q`；改动回调逻辑跑 `pytest tests/test_callback.py`；没有自动化测试时写「无自动化测试」并记待办补最小入口，按下方验证档做最小可复现验证，不默认搭一次性重型手工/浏览器验收。
- 改文档资产：跑 `python agent/docs/ai_doc.py check`（`--verify` 由人工终端/CI 执行），不通过不得声称完成。
- 需要运行才能确认的行为：动代码前先定验证档（D 仅文档只跑对应校验；T0 编译/构建+受影响测试；T1 最小行为脚本覆盖成功路径+2–3 关键边界且隔离实例 ≤1；T2 轻量 UI 冒烟默认 ≤1 次；T3 仅跨模块协议/核心状态机/高风险迁移经验收矩阵显式触发），按风险分层、同档通过即停；失败先分产品缺陷/测试脚本或夹具/环境，脚本或环境问题修后重跑不升级验证档，不靠堆重型验收补信任；结果写明验证档、命令与归类；不因代码看似质量高降档。交付后默认视为验收通过（有异议用户会主动提出），不追问验收确认；但验收命令/矩阵仍须实际执行并写明结果；项目自定义检查脚本在 plan 下被拒属设计拒绝，留到授权轮/人工终端执行并写明未执行，不得绕过或当作漏验证。
- 长时进程在任务结束或目的达成时关闭，关闭后复核并报告结果。
- 收尾三问（按内容性质，与是否改代码/是否 build/是否 plan 无关）：事实/决策/规范→`agent/docs`（`ai_doc.py`，禁手写编号；改后 dump/export/check）；可复用经验/技法/踩坑（含外部教程/调研）→`agent/knowledge/<库>/` 并同步 `00-索引.md`，先读目标库索引与目录；遗留项/后续动作（占位或未实现入口、延后取舍、已知限制/缺陷、框架缺陷、用户说以后做、被 plan 拒的检查 blocked-check）→挂起账本 `pending.py add`（plan 可用）或 `ai_doc.py new --kind todo`，发现即记，不得只写进决策后果/知识库/回复。无则各项写「无」；plan 不能落盘写「待写入 <目标>（需 do 授权）」；下次授权轮开工/交付前先 drain 挂起账本（转 T-xxx/D-/知识库或带理由 drop）；仍在讨论写「讨论中/待定」；正文出现未来/占位/后续/限制而 todo 写「无」须括注理由。
- 收尾回执四行（禁只写无需沉淀）：docs：无 / D-xxx（已落盘|待写入）；knowledge：无 / <库>#主题（已落盘|待写入）；todo：无 / P-xxx（挂起，待 do）或 T-xxx（已落盘|待写入）；审查/场景：无 / <库>#<候选与结论>（已读 3–8 条；plan 只读标待写入）；未建章节或未分编号写主题，落盘后回填。

## 边界

- ✅ 可做：改 `app/` 业务代码与 `tests/` 测试。
- ⚠️ 先问：改 `pyproject.toml`/依赖、改数据库表结构或迁移、改对外回调协议、改 `agent/docs` 结构、批量重构；删除、发布等不可逆动作先确认再执行。
- 🚫 不做：手改生成物或构建目录 `dist/`；提交密钥与本地数据库。

## 提交

- 自动本地提交：任务/决策完成后自动 commit 作小步检查点；提交前跑最小确定性验证（compile/测试/check，不强制新增测试；无可跑验证须写明未验证），检查 git status 确认不含密钥、docs.db、agent/state、备份等忽略物；验证失败不提交、不声称完成；提交后回报 commit 号与验证结果。push 永远由用户决定并在人工终端执行：agent 不 push、不改 remote、不发布；收尾（验证、重打包、本地 commit、回报结果）在同一授权轮内自动完成，不再向用户确认。

## 文档

- 真源为 `agent/docs`，用 `ai_doc.py` 读写：`search 关键词`、`get D-001 --format md`、`new` 分配编号（禁止手写）、`edit` 改已有正文（新建章节加 `--create`）、`set --status` 改状态；新会话/换模型先跑 `ai_doc.py --read-only brief`（`export/00-索引.md` 也可直接读）。
- plan 模式下必须加 `--read-only` 且写在子命令前：`ai_doc.py --read-only search 关键词`（`get/list/graph/check` 同理）；普通模式会建库/写库，只在 build 授权轮可用。
- 定型结论写回 `agent/docs`；提交前跑 `ai_doc.py dump` 与 `ai_doc.py export`。
- `docs.db` 不入库；换环境或删库后先 `ai_doc.py load --in agent/docs/docs.dump.sql` 重建。

## 知识库

- 通用/可复用原则库在 `agent/knowledge/<库名>/`；项目事实、决策、规范在 `agent/docs/`，两者不混放。
- 使用前先对照 `agent/knowledge/triggers.json` 适用范围（无清单查 `AGENTS.md` 场景入口）；命中即读该库 `00-使用说明.md` 与 `00-索引.md`，先列 3–8 条候选编号再读条目，不通读全量；确无匹配要明说依据，不得静默跳过。
- 与项目规范冲突时项目规范优先；新增/修改条目同步 `00-索引.md`，库或入口变化同步 `agent/knowledge/triggers.json`；外部检索入库协议见 `agent/knowledge/README.md`（外部来源条目记 `来源` 与 `检索日期`，不写入 `验证依据`；build 落盘并同步索引，plan 只读标待写入）；主 agent 派发子 agent 时须传入命中库、入口与审查项（如「命中库：x；入口：00-使用说明.md 与 00-索引.md；审查项：候选编号…」），集成后由主 agent 补审复核；只有跨项目可复用原则才回写模板/references。

## 未覆盖情形

- 规则未覆盖、存在歧义或被拒时：先停下提问或给出方案，不得换写法绕过或自行扩大授权；接到需求先复述理解与边界，确认后再动手；问答工具的选项确认不等于授权，仍需等待明确授权；改动先写「结构判定：根因/同类结构影响面/落点与不重构理由/边界矩阵」；触发条件为新增或修改字段、增删分支/档位/兜底、误拒漏拒、跨文件协议；能从结构或机制解决就整体重构并覆盖可预见边界，不做逐条补救式修改，确认后再动手。换工具、换语言、包进脚本、改走 HTTP/urllib 重试同类操作都算绕过。
- 宿主未触发 hook 的删除工具（如 Trae 的 `DeleteFile`）不受保护：删除只走 Shell 显式点名具体文件（可多个，禁目录/通配/递归）；规则层说明见 `agent/hook/README.md`。
