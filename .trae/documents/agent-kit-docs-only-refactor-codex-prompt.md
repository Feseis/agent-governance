# 给 Codex 的执行提示词：agent-governance 架构裁剪为「文档资产层 + 索引层」

> 直接把下面「提示词正文」整段转发给 Codex。本次只处理 agent-governance 源仓库；下游 fall 由另一轮单独处理。

---

## 提示词正文

你是本次重构的执行者。请严格按以下任务说明完成 agent-governance 源仓库的架构裁剪，不要只改 README 或重命名目录来冒充完成。

### 0. 工作目录与总目标

- 源仓库：当前工作目录（agent-governance 源仓库根目录）
- 本次只修改 agent-governance 源仓库；下游项目迁移由另一轮单独执行，本次不要触碰任何下游目录。
- 总目标：把 agent-governance 从「规则层 + 资产层 + 索引层」三层治理框架，裁剪为「文档资产层 + 索引层」两层系统。
- 保留并强化：文档写入、读取、检索、校验、持久化、导入导出、索引同步、文档资产完整性。
- 彻底移除：do 授权、plan/build 模式切换、会话授权状态、Gate 权限闸门、工具调用拦截、Shell 命令安全策略/词法解析、行为审计、宿主 Hook 配置、规则层测试与安装逻辑。
- 不再管理 Agent 能做什么，只负责 Agent 如何获取、写入、组织和维护项目文档知识。
- 不做：任务管理平台、Agent 编排框架、通用记忆系统；不引入第三方依赖（继续 Python 3.9+ 标准库 + SQLite）；不为了形式重构更换数据库、存储格式或文档协议；不改写历史评估、历史决策与 CHANGELOG 过去条目。

### 1. 前置检查与安全边界（必须先做）

1. 检查源仓库 `git status`、当前分支与 HEAD；当前应干净。若工作区有未提交改动，先报告，不要覆盖或清理。
2. 建议创建本地分支或 tag（如 `pre-docs-pivot`），后续回溯用 git；不要 push、不要改 remote、不要 `git reset`/整仓还原。
3. 旧版 agent-governance Hook 可能仍在源仓库生效（`.trae/hooks.json`、`.codex/hooks.json`）：
   - 它们会保护 `.agov/hook`、限制写/删，甚至拒绝本任务需要的删除操作；
   - **不得绕过现有安全限制**。如果被旧 Hook 拒绝，停止并报告规则号、被拒命令，以及建议用户在人工终端执行的步骤（例如在 Trae/Codex 设置里关闭项目 Hook，或先备份再移除 `.trae/hooks.json` / `.codex/hooks.json` 中 agent-governance 生成的条目）。不要换写法重试、不要拆命令绕过。
4. 任何删除或迁移前先备份：宿主 hooks 配置备份为 `.bak-<时间戳>`；文档库用 `ai_doc.py backup` 生成快照；不要删除用户数据、文档资产或历史记录。
5. 如果发现任务说明与仓库实际不符，先停下报告，不要机械按文件名删除。

### 2. 源仓库模块处置清单

按以下处置执行；删除前确认没有文档资产读写能力依赖它们。

**删除**

- `.agov/hook/` 整个目录：`mode.py`、`gate.py`、`_common.py`、`cmd_policy.py`、`shell_lex.py`、`fs_guard.py`、`net_guard.py`、`proc_guard.py`、`script_effects.py`、`doctor.py`、`sqlite_ro.py`、`trigger_digest.py`、`selftest.py`、`pending.py`、`README.md`。
- `.trae/hooks.json`、`.codex/hooks.json`。
- `.agov/knowledge/` 整个目录（源仓库只有 `README.md` 与 `_template/`，没有正式库）。
- `skill/scripts/check_knowledge.py`。
- `skill/assets/hooks/`（如存在）及打包/安装中的 hook 配置映射。
- `skill/references/02-宿主接入.md`、`skill/references/05-宿主权限兜底.md`。
- `prompts/02-闸门.md`、`prompts/03-误判.md`。

**保留并重写/更新**

- `.agov/docs/ai_doc.py`、`schema.sql`、`selftest_docs.py`、`view_template.html`：保留全部文档读写、检索、校验、导入导出、备份、软删除与 `--read-only` 能力；只更新与 hook/plan 模式有关的注释/帮助文案，不改变行为。
- `.agov/docs/docs.dump.sql`、`export/`、`backup/`、`docs.db`：保留。`docs.db` 是本地真源不入库；`docs.dump.sql` 是 git 可见层；`export/` 是阅读层。不要改 schema 或引入新存储格式。
- `.agov/docs` 内已有决策/规范/待办/手册：保留历史内容；新增一条 decision 记录本次架构裁剪（用 `ai_doc.py new/edit`，禁止手写编号），完成后执行 `dump`、`export`、`check`。
- `AGENTS.md`、`AGENTS.md.template`、`skill/assets/example-AGENTS.md`：重写为纯文档索引。删除 do/plan-build/执行授权/权限闸门/行为审计/hook 命令/pending/知识库/triggers 内容；保留文档资产入口、分类、读写方式、检索、一致性、项目卡、命令、模块、代码风格、边界、提交等与文档资产相关的内容。保留字符预算（软 6000 / 硬 8000）与薄索引原则；模板与示例的必需行保持一致。
- `skill/SKILL.md`、`skill/references/01-模型与边界.md`、`03-文档资产.md`、`04-排障与验收.md`、`06-版本控制与提交.md`、`docs/使用说明书.md`、`README.md`：重写为两层架构说明；删除 hook/do/宿主 hooks/权限/审计/知识库/triggers/pending 内容；保留安装、升级、旧版迁移、文档读写、导出、验收、提交规则。
- `prompts/01-接入.md`、`04-文档.md`、`05-可移植.md`、`06-反馈.md`、`07-AGENTS瘦身.md`：逐个审查，保留并重写为文档系统提示词；全部去掉 `do` 结尾、hook 引用与知识库校验依赖。
- `skill/scripts/install.py`：改为只安装 `.agov/docs` 与 AGENTS 模板；移除 `--host`、hooks.json 合并、`--only hook/knowledge`、hook 自检；保留 `--dry-run`、`--force`、`--append-agents`、`--no-verify`。
- `skill/scripts/verify.py`：改为文档层验证；检查 `.agov/docs` 文件、`.gitignore`、`AGENTS.md` 形态/字符预算/引用、`selftest_docs.py`、`ai_doc.py check`；移除 hooks、gate/mode、hook selftest、knowledge 检查。
- `tools/package.py`：移除 `.agov/hook`、`.agov/knowledge`、hooks.json、`check_knowledge.py` 的打包映射；保留 docs/references/scripts/assets；更新 GITIGNORE（保留 `docs.db`、`backup/`、`__pycache__/`、`AGENTS.md.bak-*`；无状态目录时移除 `.agov/state/`）。
- `tools/ci.py`：移除 hook 自测、knowledge 校验、AGENTS 机制词中与 hook 相关的检查；保留 docs 自测、`ai_doc.py check`、`check_consistency.py`、个人信息扫描、打包/SNAPSHOT、临时安装 smoke；更新 smoke 预期为文档系统。
- `tools/check_consistency.py`：重写为 docs-only 协议检查；移除 do/plan-build/hook/triggers/knowledge/pending 的必需词与过期短语；保留文档计数、AGENTS 字符预算、回执/提交等与文档工作流相关的检查，并同步新模板。
- `skill/CHANGELOG.md`：顶部新增本次破坏性重构条目（改了什么、旧项目升级动作、验证命令）；保留历史条目。

**pending 挂起账本处理**

- `pending.py` 属于任务/会话编排，不进入新架构：删除代码与文档中的挂起账本机制。
- 文档中的「挂起账本 / `pending.py add`」改为使用 `.agov/docs` 的 todo（`ai_doc.py new --kind todo`）。
- 源仓库 `.git/agent-governance/pending.jsonl` 如存在未结项：先读取并列出；可迁移为 `.agov/docs` todo 或备份保留，不要静默删除。

**旧版本迁移能力（install.py，只实现代码，不执行下游迁移）**

- 增加 `--cleanup-legacy`（支持 `--dry-run`）：
  - 只从目标仓库 `.trae/hooks.json`、`.codex/hooks.json` 中移除命令包含 `.agov/hook/gate.py` 或 `.agov/hook/mode.py` 的 hook 组；
  - 保留用户其它 Hook 与其它事件；修改前备份原文件；
  - 报告旧 `.agov/hook/`、`.agov/state/`、`.git/agent-governance/` 的存在与建议清理方式；**不要自动删除**用户数据、文档资产或已有 `AGENTS.md`；
  - 如果清理后 hooks 文件为空，可保留空结构或删除，但必须先备份并在输出中说明。
- 升级文档写清：旧 hook 配置清理、旧 `.agov/hook` 移除、文档数据保留、回滚用 git。

### 3. 验证与验收（仅源仓库）

- 编译检查：`py -3 -m compileall -q agent tools skill/scripts`（按实际存在的目录调整）。
- 文档自测：`py -3 .agov/docs/selftest_docs.py`（期望 15/15）。
- 文档校验：`py -3 .agov/docs/ai_doc.py check`。
- 一致性：`py -3 tools/check_consistency.py`。
- 全量 CI：`py -3 tools/ci.py`（需按新架构改造后通过）。
- 打包并安装到临时空项目：`py -3 tools/package.py --to <临时目录>`，再运行新产物的 `scripts/install.py --target <临时项目>` 与 `scripts/verify.py --target <临时项目>`，确认新项目可接入。
- 用临时目录模拟旧项目迁移：包含旧 `.trae/hooks.json`、`.agov/hook/`、`AGENTS.md`、`.agov/docs` 数据，运行 `install.py --cleanup-legacy --dry-run` 与正式模式，确认只清理 agent-governance 生成的 hook 项，保留用户 hooks、AGENTS 业务规则与文档数据。
- 全仓库扫描残留的 `do`、`plan/build`、`.agov/hook`、`hooks.json`、`pending.py`、`knowledge`、`triggers` 引用；历史 `evaluation/`、`skill/CHANGELOG.md`、`.agov/docs` 历史条目可保留，但要在报告中列出并说明是历史记录。
- 确认宿主原生 plan 模式不再被 agent-governance hook 干预（源仓库不再有 `.trae/.codex` hooks 配置）。

### 4. 提交与报告

- 每阶段完成本地 `git commit`（不 push、不改 remote）；提交前确认 `git status` 不含 `docs.db`、`.agov/state`、备份、密钥。
- 最终报告必须包含：
  1. 重构前后架构对比；
  2. 重构后的完整目录树；
  3. 删除/保留/拆分/迁移模块清单；
  4. 文档资产完整读写流程；
  5. 索引层与资产层交互关系；
  6. 新旧版本迁移说明（含 `--cleanup-legacy` 用法，供下一轮下游迁移使用）；
  7. 实际测试结果与未验证事项；
  8. 尚未解决的问题与剩余技术债务。
- 遇到旧 Hook 阻塞、数据不确定、用户 hooks/业务规则边界不清时，停止并报告，不要绕过、不要擅自删除。

---

## 给用户的运行前提示（不转发给 Codex 也可）

- 源仓库当前有 `.trae/hooks.json` 与 `.codex/hooks.json`；旧 Hook 会拦截删除 `.agov/hook` 和部分写操作。转发前建议先在 Trae/Codex 里关闭项目 Hook，或按 Codex 报告的人工终端步骤处理。
- 源仓库当前 git 工作区干净，HEAD `ede06fc`；可先让 Codex 建分支/tag 再执行。
- 本次提示词只改 agent-governance 源仓库；`D:\Program\program\fall` 的迁移留到下一轮单独处理。
