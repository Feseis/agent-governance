# AGENTS.md

## 项目

agent-kit：给仓库提供「授权闸门 + 文档资产 + 短索引」三层 agent 治理模型。

- 语言/工具链：Python 3.9+ / 无构建工具（仅标准库）
- 主入口：`agent/hook/gate.py`、`agent/hook/mode.py`、`agent/docs/ai_doc.py`
- 构建产物：无；发布产物由 `tools/package.py` 生成到仓库外

## 命令

| 用途 | 命令 | 说明 |
|---|---|---|
| 编译 | `py -3 -m compileall -q agent tools skill/scripts` | 工作目录 仓库根目录 |
| 规则层自测 | `py -3 agent/hook/selftest.py` | 期望 81/81 通过 |
| 文档回归 | `py -3 agent/docs/selftest_docs.py` | 期望 15/15 通过 |
| 全量校验 | `py -3 tools/ci.py` | 自检 + AGENTS 形态 + 打包哈希 + 临时安装验证 |
| 打包 | `py -3 tools/package.py --to ..\agent-kit-skill` | 覆盖式重建产物 |
| 接线 | `py -3 agent/hook/doctor.py` | 确认 hook 被宿主调用 |
| 文档校验 | `py -3 agent/docs/ai_doc.py check` | 改文档资产后必跑；`--verify` 由人工终端/CI 执行 |
| 文档回溯 | `py -3 agent/docs/ai_doc.py --read-only brief` | 新会话/换模型先看待办与近期更新 |
| 知识库校验 | `py -3 skill/scripts/check_knowledge.py --target .` | 索引引用、反向孤儿与条目时效 |

## 模块

| 路径 | 职责 |
|---|---|
| `agent/hook/` | 规则层：模式闸门、删除/下载/进程守卫与自检 |
| `agent/docs/` | 资产层：`ai_doc.py`、`view_template.html`、schema、决策/规范/待办库与 export 阅读层 |
| `agent/knowledge/` | 通用知识库骨架：`README.md` 与 `_template/` |
| `skill/` | 分发的 SKILL.md、references、安装/校验脚本与模板素材 |
| `tools/` | `package.py` 打包、`ci.py` 本地全量校验 |
| `evaluation/` | 评估报告、路线图、pilot 实验 |
| `docs/` | 使用说明书源（随 skill 分发） |

## 非常规约定

- 只用 Python 标准库 + SQLite，不引入第三方依赖；治理文件（`agent/hook`、`agent/state`）对 agent 只读，修改走人工维护流程。
- 发布产物单向生成：先改源仓库，再运行 `tools/package.py`，不反向同步；产物在 `..\agent-kit-skill`。
- 修改规则后必须同步更新 `selftest.py` 与文档中的用例数（当前 79；文档回归 15）。
- 每次改动规则层、模板或文档后，在 `skill/CHANGELOG.md` 顶部补一条（改了什么 / 升级动作 / 验证命令），随打包同步到产物与目标仓库 `agent/CHANGELOG.md`；更新能力、命令、模式注入或收尾协议时同步修订下游反馈提示词 `prompts/06-反馈.md`。
- 模板、校验或文档资产改动先在已接入的真实项目（fall）试跑，再打包；规则见 `docs/使用说明书.md` §7.4。

## 场景入口

| 触发 | 先读 |
|---|---|
| 改规则层、hook 判定或宿主边界 | `agent/hook/README.md`，再改 `agent/hook/selftest.py` 用例 |
| 改模板、`verify.py`、打包或升级 | `docs/使用说明书.md` §7、`skill/CHANGELOG.md` 与 `evaluation/roadmap.md`；改模板同步 `skill/assets/example-AGENTS.md` |
| 文档编号、状态、锚点与导出 | `skill/references/03-文档资产.md` |
| 改知识库条目、索引或新增库 | `agent/knowledge/README.md` 与该库 `00-使用说明.md`、`00-索引.md` |
| 真实使用后收集反馈、复盘与迭代 | `agent/docs` M-001（第三方使用反馈闭环）；先 `ai_doc.py --read-only search 使用反馈` |

## 代码风格

- Python 3.9+ 标准库；用 `from __future__ import annotations` 与中文文档字符串；CLI 输出中文短句，校验失败集中报告。

```python
from __future__ import annotations
def leak_words(text: str, words: tuple) -> list:
    return [w for w in words if w in text]
```

## 验证

- 改规则层：跑 `py -3 agent/hook/selftest.py`（81/81）；改文档工具或规则：跑 `py -3 agent/docs/selftest_docs.py`（15/15），失败不得声称完成。
- 改 `agent/docs` 库内容：跑 `py -3 agent/docs/ai_doc.py check`（结构校验）；`check --verify` 由人工终端/CI 执行；提交前同步 `dump` 与 `export`（含 `export/00-索引.md`、`docs.json` 与 `index.html`）。
- 改知识库条目或索引：跑 `py -3 skill/scripts/check_knowledge.py --target .`。
- 收尾三问（按内容性质，与是否改代码/是否存在 build/是否 plan 无关）：事实/决策/规范→`agent/docs`；可复用经验/技法/踩坑（含外部教程/调研）→`agent/knowledge/<库>/` 并同步 `00-索引.md`，先读目标库索引与目录；遗留项/后续动作（占位或未实现入口、延后取舍、已知限制/缺陷、框架缺陷、用户说以后做、被 plan 拒的检查 blocked-check）→挂起账本 `pending.py add`（plan 可用）或 `ai_doc.py new --kind todo`，发现即记，不得只写进决策后果/知识库/回复。无则各项写「无」；plan 不能落盘写「待写入 <目标>（需 do 授权）」；下次授权轮开工/交付前先 drain 挂起账本（转 T-xxx/D-/知识库或带理由 drop）；仍在讨论写「讨论中/待定」；正文出现未来/占位/后续/限制而 todo 写「无」须括注理由。
- 收尾回执四行（禁只写无需沉淀）：docs：无 / D-xxx（已落盘|待写入）；knowledge：无 / <库>#主题（已落盘|待写入）；todo：无 / P-xxx（挂起，待 do）或 T-xxx（已落盘|待写入）；审查/场景：无 / <库>#<候选与结论>（已读 3–8 条；plan 只读标待写入）；未建章节或未分编号写主题，落盘后回填。
- 改回执/提交/计数/触发等跨文档协议：按 `skill/references/03-文档资产.md`「协议同步清单」同步，并跑 `py -3 tools/check_consistency.py`（`tools/ci.py` 已含，不通过不得提交）。
- 打包前 `py -3 tools/ci.py` 必须全过；产物核对 `assets/SNAPSHOT.txt` 与临时安装验证。
- 需要运行才能确认的行为：动代码前先定验证档（D 仅文档只跑对应校验；T0 编译/构建+受影响测试；T1 最小行为脚本覆盖成功路径+2–3 关键边界且隔离实例 ≤1；T2 轻量 UI 冒烟默认 ≤1 次；T3 仅跨模块协议/核心状态机/高风险迁移经验收矩阵显式触发），按风险分层、同档通过即停；失败先分产品缺陷/测试脚本或夹具/环境，脚本或环境问题修后重跑不升级验证档，不靠堆重型验收补信任；结果写明验证档、命令与归类；不因代码看似质量高降档。交付后默认视为验收通过（有异议用户会主动提出），不追问验收确认；但验收命令/矩阵仍须实际执行并写明结果；项目自定义检查脚本在 plan 下被拒属设计拒绝，留到授权轮/人工终端执行并写明未执行，不得绕过或当作漏验证。

## 边界

- ✅ 可做：改 `agent/hook`、`agent/docs`、`agent/knowledge`、`skill/`、`tools/`、`docs/`、`evaluation/` 的源码与文档。
- ⚠️ 先问：改受保护路径的判定逻辑、改打包产物结构或闸门默认语义、跨模块重构；删除、发布等不可逆动作先确认。
- 🚫 不做：手改发布产物 `..\agent-kit-skill`；提交 `docs.db`、`agent/state` 与本地数据。

## 提交

- 自动本地提交：任务/决策完成后自动 commit 作小步检查点；提交前跑最小确定性验证（compile/测试/check，不强制新增测试；无可跑验证须写明未验证），检查 git status 确认不含密钥、docs.db、agent/state、备份等忽略物；验证失败不提交、不声称完成；提交后回报 commit 号与验证结果。push 永远由用户决定并在人工终端执行：agent 不 push、不改 remote、不发布；收尾（验证、重打包、本地 commit、回报结果）在同一授权轮内自动完成，不再向用户确认。

## 文档

- 真源为 `agent/docs`（`docs.db` 不入库，`docs.dump.sql` 与 `export/` 入库），用 `ai_doc.py` 读写：`search 关键词`、`get D-001 --format md`、`new` 分配编号（禁止手写）、`edit` 改已有正文（新建章节加 `--create` 或 `--after/--before`）、`set --status` 改状态、`--read-only brief` 做会话回溯；定型结论写回 `agent/docs`，提交前跑 `ai_doc.py dump` 与 `ai_doc.py export`（同时生成 md 镜像、`docs.json` 与 `index.html` 查看页，export 已启用时写命令自动同步）；手册见 `docs/使用说明书.md` 与 `skill/references/`。

## 知识库

- 通用/可复用原则库在 `agent/knowledge/<库名>/`；项目事实、决策、规范在 `agent/docs/`，两者不混放。
- 使用前先对照 `agent/knowledge/triggers.json` 适用范围（仅提示，不强制拦截；无清单查 `AGENTS.md` 场景入口）；命中即读该库 `00-使用说明.md` 与 `00-索引.md`，每次命中都列 3–8 条候选再读条目（后续轮/小改同样），不通读全量；确无匹配要明说依据，不得静默跳过。
- 与项目规范冲突时项目规范优先；新增或修改条目必须同步更新该库的 `00-索引.md`，库或入口变化同步 `agent/knowledge/triggers.json`；外部检索入库协议见 `agent/knowledge/README.md`（外部来源条目记 `来源` 与 `检索日期`，不写入 `验证依据`；build 落盘并同步索引，plan 只读标待写入）；主 agent 派发子 agent 时须传入命中库、入口与审查项。

## 未覆盖情形

- 规则未覆盖、存在歧义或被拒时：先停下提问或给出方案，不得换写法绕过或自行扩大授权；接到需求先复述理解与边界，确认后再动手；问答工具的选项确认不等于授权，仍需等待明确授权；改动先写「结构判定：根因/同类结构影响面/落点与不重构理由/边界矩阵」；触发条件为新增或修改字段、增删分支/档位/兜底、误拒漏拒、跨文件协议；能从结构或机制解决就整体重构并覆盖可预见边界，不做逐条补救式修改，确认后再动手；宿主未触发 hook 的删除工具（如 Trae 的 `DeleteFile`）不受保护，删除只走 Shell 显式点名具体文件（可多个，禁目录/通配/递归），详见 `agent/hook/README.md`。
