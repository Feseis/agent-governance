# hook 层

把"可判定的硬约束"从提示词里搬出来，由宿主在工具调用前执行。判定结果用退出码表达，不依赖模型自觉。

## 退出码

| 码 | 含义 | 宿主行为 |
|---|---|---|
| 0 | 放行 | 继续执行工具 |
| 2 | 拒绝 | 阻断本次调用，把 stderr 的人读原因回给模型 |
| 其它 | —— | **不要用**。Claude Code 等宿主把 1 当作非阻塞错误，工具照常执行，等于开门 |

脚本出错时也必须以 2 退出（`_common.ERROR == 2`），这是 fail-closed 的落点。

## 脚本

| 文件 | 职责 | 触发时机 |
|---|---|---|
| `_common.py` | 事件解析（`script` 仅 shell 类工具读取）、受保护路径判定、状态读写、审计（脱敏 + `cmd_len` + `rules` 规则层指纹） | 被其他脚本 import |
| `shell_lex.py` | 引号/转义感知的词法层：分段、`Word` 模板与动态标记（活跃变量/命令替换/通配）、重定向目标；引号内字面量、bare 通配与活跃语法单一真源 | 被 cmd_policy/script_effects/fs_guard import |
| `mode.py` | 末词判定（去尾空白后末词独立 `do` 或 `/do` → build，其余 plan；`todo`/`undo`/`do。` 不算标记；不做否定/问句/引号/围栏/长文本判断）、写会话槽、首轮 brief 摘要与按需的 `triggers.json` 触发摘要注入（`UserPromptSubmit`：首轮/改动类/检索类/build 注入，纯问答后续轮省略）；全文扫描改动词与路径/文件类型；WorkBuddy 适配：`UserPromptSubmit` 用 `workbuddy:<sid>` 会话槽（无 `turn_id`，不绑轮次），`is_internal_continuation=true` 的内部续跑消息不改写槽、不输出上下文；`classify`/`explain` 只读诊断；触发摘要委托 `trigger_digest.py`；`hint` 为可注入短约束，`note` 仅人读不注入；上下文按消息分层：plan 纯问答只留最小约束（问答确认≠授权+验证档），改动类加结构判定契约，检索类加外搜提醒，build 恒全量；判定头说明宿主默认模式不参与判定并引导用户用「… do」回复；交付可见性提醒（声称界面/编辑器可见须核对入口可达与目标可见） | 用户消息到达时 |
| `trigger_digest.py` | 触发摘要单一预算渲染器（mode/doctor/check_knowledge 共用）：固定骨架（全部库 id + 精简尾注）后按优先级分配预算，hint 均衡水位分配（完整/截断 `…`/极少预算时显式省略并记录），再填 scope/actions/entry；返回 `text` 与 hint 覆盖元数据 | 被 mode/doctor/check_knowledge import |
| `pending.py` | 会话挂起账本（状态目录 `pending.jsonl`）：`proposed`（plan 阶段待转正暂存，build 用 `ai_doc.py promote-pending` 转 T-xxx；旧 `todo` 兼容映射）/延后取舍/占位/限制/上游框架缺陷/被阻塞验证；plan 可用 `add`/`list`，`resolve`（须非空 `--ref`）/`drop` 仅 build，build 不新增 `proposed`/`todo`（`R-PENDING-PROPOSED`）；锁诊断区分打开失败（权限/占用，不可重试）与锁竞争超时（可重试）并保留 errno/winerror；摘要预算内优先全文，放不下改全部 `P-xxx[kind]` 短标签不丢编号 | 发现遗留/阻塞项或收尾时 |
| `cmd_policy.py` | 命令分析：委托 `shell_lex` 分段/分词/重定向，动词 → 能力（read/write/delete/state/exec/eval/unknown）与写/删目标；`python -c` 交 `py_analysis.readonly_expr` 严格白名单、`awk` 保守只读（合并所有 `-e/--source` 程序后扫描；`-i inplace` 按 write；`-f`/`-l`/未知 `-` 选项拒绝） | 被 gate / fs_guard import |
| `py_analysis.py` | Python 内联脚本静态分析：`readonly_expr`（AST 严格只读白名单：json/re/math/datetime/pathlib/collections/itertools/string 只读属性与只读方法，open 仅只读模式；拒绝 os/sqlite3/json.dump/写方法/dunder/getattr/动态调用）与 `analyze_script`（提取写/执行目标，解析 `Path.cwd()`/`Path(".")`/`os.getcwd()` 等动态根；unknown 只返回写/执行 sink 及其传递赋值里的 `risk_literals`，供 gate 按实际写目标判定，不再扫全文） | 被 cmd_policy / gate import |
| `gate.py` | 总闸：mode + 工具 + 命令能力；build 下 Python 内联脚本先按 AST 实际写目标判受保护路径（仅字符串/注释含受保护字样不算写入，unknown 回退行内扫描） | 每次工具调用前 |
| `fs_guard.py` | 删除红线：只允许显式点名具体文件（可一次多个，禁目录/通配/递归/受保护） | 被 gate 调用 |
| `net_guard.py` | 下载与依赖拉取红线 | 被 gate 调用 |
| `script_effects.py` | 治理脚本效果单一真源（子命令/写面/选项解析/脚本身份） | 被 cmd_policy 调用 |
| `proc_guard.py` | 长时进程登记与残留检查（running/exited/stale 状态机） | 被 gate 调用 / 收尾时手动 |
| `selftest.py` | 107 组边界用例回归（含 Codex / pi 宿主适配组） | 安装前、改动后 |
| `doctor.py` | 安装自检：hook 是否真被调用、规则指纹、实际触发摘要（档位/长度/hint 完整/截断/省略/文本）、挂起项（含陈旧）、宿主覆盖提醒（Trae DeleteFile / Codex apply_patch / WorkBuddy 用户级 `settings.json` / pi `.pi/extensions` 的兜底提示）、审计 `--stats`/`--denies`/`--since`/`--rules`/`--feedback`/`--group`/`--json`（只读，不写状态；读 `audit.1.jsonl`+`audit.jsonl` 两代） | 装完、怀疑没生效、复盘反馈时 |
| `feedback.py` | 自反馈事件流只读聚合 `summary`（按宿主/会话工具调用次数/四类诊断）、`report`（M-001 反馈数据底稿 Markdown）、`status` 与 `export --out` 导出（默认不含命令摘要） | 复盘反馈、收尾统计 |
| `host_runtime.py` | Codex 宿主观察事件适配与诊断归并（PermissionRequest/PostToolUse/SubagentStart/SessionStart，只读摘要注入） | Codex 宿主调用时 |
| `sqlite_ro.py` | 受控只读 sqlite 查询（URI `mode=ro` + `query_only` + authorizer 仅允许读；单条 SQL、拒绝点命令与写函数、行数上限）；plan/build 只读放行 | 需要只读取数时（替代直接 `sqlite3`） |

## 消息、补丁和并发

`do` 只是启用 build 的标志：消息去尾空白后末词是独立 `do` 或 `/do` 即 build，其余一律 plan（不做否定/问句/引号/围栏/长文本判断）。`do` 标记区分大小写且不能被字母粘连（`todo`/`undo` 不算），末尾句读（如 `do。`）不算标记。判 plan 的原因码只有 `empty` 与 `no-marker`：`mode.py explain "<消息>"` 可直接查看。新会话槽只保留消息摘要哈希，不保存原话尾部。doctor 分列消息槽和工具审计，并按当前数据估算固定、常规和首轮注入字符数。注入分层只影响提示内容（不改变授权判定）：全文扫描改动词与路径/文件类型，纯问答 plan 只留最小约束，触发摘要按首轮/改动类/检索类/build 注入。

完整的 apply_patch 补丁即使用 command 字段传递，也只分析声明的增改删和移动目标。缺少目标或混入独立命令时拒绝。Shell 中的命令照常检查。Windows 读取中文文件可用 Get-Content -Encoding UTF8。已登记的 Python 入口支持 -X utf8，其他解释器参数仍按原策略处理。

pending.jsonl 写者在同一把系统文件锁内读取、校验、取号或关闭，再追加并同步。锁文件打开失败（权限/只读/杀软占用）报“无法打开”并保留 errno/winerror、提示重试通常无效；加锁竞争超时报“被其他进程占用”并提示可稍后重试；重号、坏行报错先人工核对原始记录。锁文件可以保留，进程退出自动释放。不要让新旧版本同时写同一账本。

## 判定顺序

1. 事件里没有工具名 → 拒绝（`R-GATE-NOEVENT`）。
2. 只读工具 → 放行。带动作语义的宿主工具（如 `Schedule`）只放行白名单 action（`get`/`list`），其余按写工具；动作缺失按未知处理。
3. 命令分析（`cmd_policy.analyze`）：按引号感知分段，剥离重定向与空设备（`/dev/null`、`nul`），得到每段能力：
   - `read`：只读动词/子命令（文件查看、git 只读子命令含 `check-ignore`、PowerShell 只读 cmdlet、`javap`、`xargs` 后接只读白名单命令、`ForEach-Object` 脚本块内全部只读、`awk` 合并全部 `-e/--source` 程序后无写/管道/system 的保守只读、`python -c` 命中 `py_analysis` 严格只读白名单、白名单治理脚本等）；
   - `write`：显式写/变更命令、写向真实文件的重定向、只读动词的写出口（`sort -o`、`uniq <in> <out>`、`xxd in outfile`、`git --output`、`awk -i inplace`）；
   - `delete`：删除类动词；
   - `state`：治理脚本写状态/改模式或执行条目命令（`mode.py set/reset`、`proc_guard check/record/clear`、`ai_doc check --verify`、`check_all --verify`）；
   - `exec`：任意脚本与解释器（未命中只读白名单的 `python -c`、未知 `-m` 模块、`node -e`、自定义脚本、`sh -c` 等）；
   - `eval`：含 `$(`、反引号、`<(`、`>(` 等命令替换；
   - `unknown`：其他；引号未闭合直接判为解析失败（fail-closed）。
3b. git 策略：plan 下 `git push` 拒绝（`R-GIT-PUSH`）；build 下普通 `git push` 放行（自动 commit 后直接 push），force push（`--force`/`-f`/`--force-with-lease`）仍拒（`R-GIT-PUSH`）；`git remote add/remove/rm/rename/set-url/set-branches/set-head/prune` 拒绝（`R-GIT-REMOTE`）；`git reset`、`git checkout/restore/switch`（`-b`/`-c` 创建分支豁免）、`git stash`（`list`/`show` 豁免）、`git apply/merge/rebase/cherry-pick/revert/clean/am` 拒绝（`R-GIT-REWRITE`）；powershell/cmd 包装段做同样规则的字符串兜底。`git add`/`git commit` 等本地操作在 build 放行，但受保护/上游同步文件不纳入 agent 提交：`git add` 显式 pathspec 命中受保护路径（`.git`、`.agov/hook`、`.agov/state`）或上游同步文件（配置 `commit_guard_paths`，默认 `.agov/UPSTREAM.md`、`.agov/CHANGELOG.md`、`.agov/INSTALLATION.json`、`.agov/.install-journal.json`）直接拒（`R-GIT-PROTECTED`）；全量暂存（`git add .`/`-A`/`-u`/`-p`）、`git commit -a` 与裸 `git commit` 运行时查 `git status --porcelain` / `git diff --cached --name-only`，有受保护/上游改动即拒、干净放行，查询失败 fail-closed。
4. 状态写判定（所有模式）：命中 `state` 段即拒（`R-STATE-WRITE`），状态与条目 verify 只由宿主事件、人工终端或 CI 管理。
5. 未解析写目标判定：`write` 段的写目标含变量动态展开、通配或命令替换时拒（`R-UNRESOLVED-TARGET`），原因指出动词与未解析目标片段；同命令内 `VAR=字面量` / PowerShell `$var = 字面量` 可静态传播。heredoc/here-string 数据区不当作写目标；PowerShell `-Value`/`-Encoding` 等选项值与 `{...}`/`@(...)`/`@{...}`/类型字面量等表达式不作为写目标（`Set-Content -Path x -Value "{@(...)[$i]}"` 放行，`-Path $ROOT/x` 仍拒）；`bash <<EOF` 等交给解释器执行的正文仍保留受保护路径行内扫描；plan 下含数据区的命令维持 fail-closed（`R-PLAN-SHELL`）。
5b. 挂起账本写限制：build 下 `pending.py add --kind proposed|todo` 拒绝（`R-PENDING-PROPOSED`），跨轮待办直接 `ai_doc.py new --kind todo` 或 `promote-pending`；plan 仍可登记 `proposed`。
6. 受保护路径判定（所有模式）：只读段永远放行；`write`/`delete` 段只看声明或解析出的真实写入/删除/移动目标；`exec`/`eval`/`unknown` 段看命令里的路径参数（build 下 `exec`/`eval` 另做行内路径字样兜底）。Python 内联脚本（`python -c` / `python - <<EOF`）在 build 下先交 `py_analysis.analyze_script(code, cwd=分段工作目录)` 按实际写目标判定：解析 `Path.cwd()`/`Path(".")`/`os.getcwd()` 等动态根；无写、写目标可解析、或可解析脚本的 unknown sink 传递出的字符串均不命中受保护路径（含通配根覆盖判断）即跳过行内字样扫描，字符串/注释/无关替换数据里的受保护路径不算写入；仅脚本为空/超长/语法错误等无法解析时回退原有行内扫描（fail-closed），真写受保护路径与未知 sink 内受保护字面量仍拒。路径按 realpath 比较，覆盖 `..`、反斜杠、盘符、大小写、8.3 短名与符号链接/junction。命中即拒（`R-PLAN-PROTECTED` / `R-PROTECTED`）。`protected_paths` 配置优先：即使对白名单脚本，真实写目标落在受保护范围仍拒。plan 下含控制流（`for/while/if` 等）的命令先归因 `R-PLAN-SHELL`（控制流提示），不再被循环头/体里的路径字样误判 `R-PLAN-PROTECTED`；build 下仍保留受保护路径 token 兜底。
7. plan 模式下：
   - 写类工具 → 拒绝（`R-PLAN-WRITE`）；
   - 已知写/安装命令（gradle 构建、git 写、pip/npm 等依赖安装）→ 拒绝（`R-PLAN-CMD`）；
   - shell 命令：任一分段不是 `read` 即拒（`R-PLAN-SHELL`），并按能力给定向提示（`ai_doc.py` 提示改用 `--read-only` 或 `--read-only check`；`python -c` 含 sqlite3 提示 `sqlite_ro.py` 用法；`check_all` 提示只读替代；控制流拒绝后先说明方案，任意脚本提示属设计限制、需 `do` 进入 build）；控制流先于受保护路径归因，循环内只读动词（`cmp`/`diff`）也按控制流拒绝；PowerShell 管道别名 `select`（`select Name` / `select -Last 22` / `select -First 10`）仅当参数为只读属性名或 Select-Object 参数时归一为 `select-object` 只读，POSIX `select x in ...; do ... done` 仍按控制流拒绝；PowerShell 括号子表达式 `(...)`/`@(...)` 与属性/索引链（`(Get-ChildItem x).Count`）按内层全只读判 read，方法调用/静态调用/赋值仍拒；拒绝原因附命中分段（控制流段或首个非只读段，截断 120 字符）；
   - `Agent`/`subagent`/`DeferExecuteTool`/`SendMessage`/`TeamCreate` 等委托类默认放行（plan/build 都可用），子代理内部工具沿用同一会话模式；`mcp__*` 等未知工具仍拒绝（`R-PLAN-UNKNOWN`）。只读工具白名单在 `_common.READ_TOOLS`（含 `tool_search`/`toolsearch` 工具发现与展示类；宿主工具名只加白名单，不按宿主分叉）。
   - **委托槽（子代理）授权继承**（D-065）：`mode.py set --stdin-json` 收到 `parent_session_id`（或环境变量 `AGENT_GOVERNANCE_PARENT_SESSION`）且不等于自身会话时，槽记 `origin=delegated` + `parent_session_id`，**不按任务文本末词判授权**（子任务文本里的 do 无效，记审计 `R-DELEGATE-NOAUTH`），模式实时跟随父槽：父 build 才 build，父 plan/父槽缺失/循环一律 plan；`effective_slot` 每次实时读父槽，所以父降级子随降、父恢复子随恢复。
8. 删除红线；联网只限制依赖安装/拉取（`pip/npm/apt/git clone|fetch|pull` 等未授权仍拒 `R-NET-NOAUTH`）；HTTP 访问资料（curl/iwr/irm/WebFetch 等）默认放行，写盘/上传按普通写操作处理。
9. 登记长时进程，放行。

所有拒绝的 hint 末尾附统一动作：被拒即停，不拆命令、不换工具/语言重试，说明原因与方案，仅需写入或执行时申请 `do`。

只读能力表在 `cmd_policy.py`（`READ_SIMPLE`，含 `netstat` 等本机只读诊断命令与 PowerShell `Select-Object` 只读别名 `select`；`GIT_READ_SUBCMDS`），治理脚本效果统一在 `script_effects.py`（单一真源）；要放开某条命令，改那里并补一条 selftest 用例。引号/转义语义只在 `shell_lex.py` 判定：单引号内与 `\$` 是字面量，`\\$VAR` 仍展开，通配 `*?` 只在 bare 生效（Windows 风格删除动词对引号内通配仍保守拒绝），引号内 `$(...)`/反引号是字面量。
治理脚本按“子命令 + 参数实例”声明效果（选项重复取最后值、`allow_abbrev=False`）：
- `ai_doc.py`：`--read-only` + 只读子命令（含 `brief`/`check`）为 `read`；`remap-anchor --dry-run` 为 `read`；`new/edit/set/link/import-md/load/backup/dump/export/promote-pending/sync/remap-anchor` 与普通 `search/get/list/graph/brief/check` 按声明的写面判定（`new/edit/set/link/import-md/promote-pending/remap-anchor` 声明 `.agov/docs/docs.db`、`docs.dump.sql` 及自动刷新的 `.agov/docs/export`、`.agov/view`；`sync` 声明 `docs.dump.sql`、`export`、`.agov/view`；`new` 支持 `--section 名称=正文`（可重复）、`--section-file 名称=路径` 与 `--status` 一次写完整条目；`edit --from-file -` 从 stdin 读正文；`dump --out`、`export --out` 取参数实例落点；`--from-file/--in/--dir` 是读输入）；`check --verify` 会执行条目命令，归 `state`；`-h/--help` 放行；
- `mode.py`：仅 `get`/`classify`/`explain`/`--help` 放行，`set/reset` 为 `state`；
- `pending.py`：`add`/`list` 为 `read`（仅追加独立挂起账本，plan 可用；build 的 `add --kind proposed|todo` 由 gate 归 `R-PENDING-PROPOSED` 拒绝；`script_effects.PLAN_WRITE_EXCEPTIONS` 是 plan 例外单一真源，`mode.py` 注入文案由它派生）；`resolve`/`drop` 为 `write` 且声明目标为空（仅 build 放行）；其他子命令 `exec`；`-h/--help` 放行；
- `proc_guard.py`：仅 `check --read-only`（可带 `--ignore-stale`）放行，`check`/`record`/`clear` 为 `state`；
- `doctor.py`、`sqlite_ro.py`、`selftest.py`、`.agov/docs/selftest_docs.py`、`scripts/verify.py`、`scripts/check_knowledge.py`：诊断/受控只读脚本，`read` 且无写盘副作用；`-h/--help` 放行；直接 `sqlite3` 不在只读表（CLI 点命令、`-cmd`、`writefile()`、多语句无法静态约束），plan 下拒绝并提示改用 `sqlite_ro.py`；
- `scripts/check_all.py`：`--help` 为 `read`；普通执行为 `exec`（会跑编译并写 docs 库，plan 拒绝）；`--verify` 会执行条目 verify，归 `state`（仅人工终端/CI）；
- `scripts/install.py`：`--dry-run`/`--help` 为 `read`；其余按 `--target`、`--only`、`--host` 声明写面，`--target .` 或 `--only hook` 写 `.agov/hook` 命中受保护；`--only docs` 在 build 放行；缺/动态 target 走 `R-UNRESOLVED-TARGET`；
- 脚本路径/`python -m` 模块只认仓库内规范脚本（或带产品签名的分发脚本），仓库外同名脚本、影子模块、符号链接别名不冒充；未知脚本、未命中只读白名单的 `python -c`、未知 `-m` 模块、`node -e`、裸解释器维持全量 token 扫描与行内字样兜底（fail-closed）。
- PowerShell `-Command` / `-c` 包装器：内层脚本交给同一 `analyze()` 解析，仅当内层全部分段为 `read`、不含命令替换且不嵌套 `powershell/pwsh` 时判 `read`；内层含写/删/未知、`-EncodedCommand`、`-File` 等维持 `exec`（build 下受保护路径的行内扫描保留）。
- POSIX shell / cmd 包装器（Codex 常见 `bash -lc "…"`、`sh -c …`、`cmd /c …`）：同样解包后交回 `analyze()`，仅内层全只读才判 `read`；脚本文件、`-s`、裸解释器、`cmd /k` 与嵌套包装器维持 `exec`。不解包会让 plan 下所有只读命令被拒，闸门等于失效。
- 补丁式写工具（Codex `apply_patch`）：从补丁文本的 `*** Add|Update|Delete File:` 与 `*** Move to:` 取真实写/删目标，按目标判定受保护路径与删除红线；只对名字含 `patch` 的工具生效，`Write/Edit` 正文里出现补丁文本不算目标。

`audit.jsonl` 的 `cmd` 摘要写入前会脱敏（`token/password/secret/api-key`、URL 查询参数、`Authorization`/`Bearer` 值 → `***`），再截断 200 字符；feedback 的 `policy` 事件另存 `reason`、`hint`、`tool_kind`、`cmd_full` 与 `cmd_len`（`cmd_digest` 兼容保留）。每条记录带 `rules` 规则层指纹（`.agov/hook/*.py` 内容哈希前 12 位），与 `doctor` 输出的「规则指纹」比对可区分升级前旧记录与当前规则层缺陷；复盘用 `doctor.py --stats [--since TS] [--rules 指纹]`（含按规则/规则指纹/日期/指纹×规则分布，读 `audit.1.jsonl`+`audit.jsonl` 两代）与 `doctor.py --denies [--since TS] [--rules 指纹] [--last N] [--group]`（`--group` 按规则/指纹/命令形态聚合并标出只读命令误拒候选，`--json` 输出结构化结果）；默认输出列出挂起项数量、陈旧项（>7 天）与前 5 条。
静态命令解析的已知边界：heredoc/here-string 正文按数据区屏蔽（不作为写目标/重定向；plan 仍 fail-closed）；Python 内联脚本（`python -c` / `python - <<EOF`）在 build 下先按 AST 实际写目标判受保护路径（解析 cwd 动态根；unknown 只查写/执行 sink 及其传递赋值里的受保护字面量；注释/无关替换数据不算写入；仅无法解析脚本时回退行内扫描 fail-closed），其他解释器执行时保留受保护路径行内扫描；PowerShell `ForEach-Object` 脚本块仅在块内命令全部只读时放行（跨管道断开的 `{... | ...}` 先合并再判定），其他 PowerShell 脚本块、变量间接拼接等无法完全静态判定，按 fail-closed 处理或受限于字符串扫描；`xargs` 仅后接只读白名单命令时放行；对抗式绕过请用 OS/容器沙箱。
`ai_doc.py` 在 plan 下只放行 `--read-only` 形式（如 `--read-only check`、`--read-only search`）；非 `--read-only` 的只读子命令在 build 放行。
`scripts/verify.py`、`scripts/check_knowledge.py` 属诊断脚本，放行；`python -c` 仅命中 `py_analysis.readonly_expr` 严格白名单（只读模块/只读方法/只读 open）才在 plan 放行；`node -e`、未知 `python -m`、任意自定义脚本、`sh -c` 不静态判定为只读（设计拒绝，需进入 build）。
网络策略：资料访问（curl/wget/Invoke-WebRequest/iwr/irm 等只读请求，含外网）默认放行，plan/build 都可用（写盘 `-o`/`-OutFile`、上传/POST 按写操作判定）；依赖安装与拉取仍需 `--allow-download` 或 `allow_network`。`gh` 仅只读子命令（auth status、repo/pr/issue/release/run view|list）、`node --version`、`du`、`tasklist` 等纳入只读白名单。
删除红线按分段解析：一次可点名多个具体文件；禁止目录、通配符、递归、受保护路径；重定向（如 `2>/dev/null`）与后续 `; ls dir` 不再影响删除目标判定。

**plan 是单向门**：`mode.py` 本身在受保护路径里，agent 在 plan 与 build 下都无法改动治理文件。出口只有两个——用户下一条以 `do`（或 `/do`）结尾的消息（`UserPromptSubmit` 重设），或人工在终端执行 `mode.py set`（会写成通配会话 `*`）。该只读约束同样适用于源仓库自举与升级：改 `.agov/hook` 由人工终端 `git apply <补丁>` 后运行 `tools/release.py`，或人工编辑；`install.py --only hook|knowledge` 与全量安装也由人工终端执行；agent 在 build 下只做 `--only docs` 与文档数据。

## 事件约定

从 stdin 读一个 JSON。字段名做宽松归一，以下写法都能识别：

```
tool / tool_name / name / action        -> 工具名
tool_input / input / arguments / params -> 工具参数（dict）
command / cmd / shell                   -> 命令文本（script 仅 shell 类工具读取，浏览器 evaluate 的 JS 不当命令）
message / user_message / prompt / text  -> 用户原话
payload / data / event_data             -> 包裹层，会自动展开
```

如果宿主的事件格式不在上面这些里，改 `_common.flatten()` 一处即可。事件解析失败时 gate 一律拒绝，不会默认放行。

## 宿主配置

> hook 脚本需要独立配置进智能体软件，请结合智能体对话完成配置。事件名与字段以宿主文档为准。

**Claude Code**（`.claude/settings.json`，退出码模式，最稳）：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          { "type": "command", "command": "python .agov/hook/gate.py" }
        ]
      }
    ]
  }
}
```

若要用 Claude Code 的结构化协议（stdout JSON、exit 0），加 `--emit claude`。两种都不支持时以退出码模式为准。

**Codex**（项目级 `.codex/hooks.json`，本仓库已带一份 `assets/hooks/codex.json` 的同款）：`PreToolUse` 与 `UserPromptSubmit` 分别执行 `gate.py` 与 `mode.py set --stdin-json`。打包模板同时提供 POSIX `command` 与 PowerShell `commandWindows`：从 Git 根目录定位脚本、过滤 Microsoft Store 的 `python.exe` 别名、以 `-X utf8` 执行并回传退出码。两条额外要求：**必须用 `/hooks` 信任**，命令串改动（哈希变化）会让信任失效并静默跳过；只支持带 hooks 的 Codex 版本。

**Trae**（项目级 `.trae/hooks.json`，本仓库已带一份；模板同打包产物 `assets/hooks/trae.json`）：两个事件使用 PowerShell 命令，从 Git 根目录定位 `.agov/hook/`（非 Git 回落到当前目录），过滤 `Microsoft\WindowsApps` 下的 `python.exe`，设置 `$env:AGENT_GOVERNANCE_HOST='1'` 后以 `-X utf8` 执行，并用 `exit $LASTEXITCODE` 回传退出码（0 放行、2 阻断）。`install.py --host trae` 会把旧版 `$env:AGENT_GOVERNANCE_HOST='1'; py -3 ...` 命令原位升级并保留同组其他 hook；macOS/Linux 需把命令改写成 POSIX 形式（`AGENT_GOVERNANCE_HOST=1 python3 -X utf8 ...`）。

**WorkBuddy**（**用户级** `settings.json`：`$WORKBUDDY_CONFIG_DIR` 优先，未设置时写入所有已存在的配置目录——AI 版 `~/.workbuddy-ai`、CN 版 `~/.workbuddy`；桌面端 CLI 以 `--setting-sources user` 启动，项目级 `<repo>/.codebuddy/settings.json` 不参与加载）：安装器把 hook 合并写入 `hooks` 键并保留其他设置（首次写入备份 `settings.json.bak-<摘要>`）；接入 `PreToolUse`（`gate.py`）与 `UserPromptSubmit`（`mode.py set --stdin-json`）两个事件，并设置 `AGENT_GOVERNANCE_HOST=1`、`AGENT_GOVERNANCE_ADAPTER=workbuddy`。Windows 上命令由 WorkBuddy 内置 Git Bash 执行，必须写 bash 语法：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "hooks": [
          { "type": "command", "command": "AGENT_GOVERNANCE_HOST=1 AGENT_GOVERNANCE_ADAPTER=workbuddy python -X utf8 .agov/hook/gate.py" }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          { "type": "command", "command": "AGENT_GOVERNANCE_HOST=1 AGENT_GOVERNANCE_ADAPTER=workbuddy python -X utf8 .agov/hook/mode.py set --stdin-json" }
        ]
      }
    ]
  }
}
```

WorkBuddy 事件没有 `turn_id`，授权按会话级绑定（`workbuddy:<sid>` 槽，不绑轮次）；`is_internal_continuation=true` 的内部续跑消息不改写模式槽，避免任务中途被降回 plan。退出码 2 时 WorkBuddy 优先取 stdout JSON 的 `reason`，因此拒绝输出把规则号与 `hint` 合并进 `reason`（审计记录仍保留原始 `reason`，`hint` 字段也照常输出）。WorkBuddy 宿主对 hook 超时/启动失败会阻断工具，但脚本非 0/非 2 退出或宿主内部异常时可能 fail-open（本脚本自身仍 fail-closed 退出码 2）；未覆盖的工具靠宿主沙箱/审批兜底，并按「宿主工具覆盖检查」逐项探针确认。查看 WorkBuddy 会话槽用 `mode.py get --session workbuddy:<session_id>`。

两条硬要求：

- **两个事件都要接**。只接 `PreToolUse` 时，一旦 agent 自己调过 `mode.py set`，上一轮的 build 会一直生效，直到状态被覆盖；`UserPromptSubmit` 负责让每条新消息重新判定。
- **文件写了不等于生效**：用户级配置改动后需重启 WorkBuddy 或开新会话；同机并存 AI 版与 CN 版时只装到了哪个配置目录，哪个版本才生效；排障看 输出 面板的 `Agent Hooks` 日志与 `doctor.py`。

- 缺少用户消息事件时，已有授权可能延续。请恢复接线，必要时由人工终端重置。agent 自行调用 `mode.py set/reset` 会被拒绝。

**pi**（项目级扩展 `.pi/extensions/agent-governance.ts`，模板 `assets/hooks/pi.ts`，源 `skill/assets/hooks/pi.ts`）：pi 没有外部命令 hook 机制，宿主侧是运行在 pi 进程内的 TypeScript 扩展；它只是**薄传输层**，不写判定规则：`input`（用户消息）以 stdin JSON 调 `mode.py set --stdin-json`（`hook_event_name`、`session_id`、`prompt`）；`context`（每次模型请求前）把判定说明临时挂到当次请求（不落会话记录；同一轮第二次及以后的请求由扩展剥离「〔首步〕…；」复述限定句，避免每步重复合陈述）；`tool_call`（工具执行前，含嵌套/子工具调用）以 stdin JSON 调 `gate.py`，退出码 2 → `{block:true, reason}`。扩展以 `AGENT_GOVERNANCE_HOST=1`、`AGENT_GOVERNANCE_ADAPTER=pi` 调脚本，过滤 `WindowsApps` 下的 Python 别名并回退 `py -3`；脚本/解释器缺失、超时（30 秒）与异常一律 fail-closed 阻断；找不到 `.agov/hook/gate.py` 的非 agent-governance 仓库静默放行。pi 事件没有 `turn_id`，授权槽为会话级（`session_id` 原样入槽，同 Trae）；`.pi/extensions` 属 project trust 资源，**未信任则扩展不加载（无判定、无审计）**；`install.py --host pi`（默认全宿主已含 pi）写入，模板变更时原位覆盖。查看会话槽用 `mode.py get --session <session_id>`。

## Codex 事件与诊断

本版 Codex 接线将授权绑定到 UserPromptSubmit 和 PreToolUse 中的会话、轮次标识。缺少标识、不同轮次或冲突的消息均按 plan 处理。PermissionRequest 只记录请求，PostToolUse 只记录宿主报告，输出和审批未知时留空。诊断只关联同一调用标识，不从允许、权限模式或接线文件推断实际权限。运行状态无法写入时从宿主输出查看失败。SubagentStart 与压缩后的 SessionStart 只注入只读摘要。宿主接线变更需人工复核并重新信任。

运行 python .agov/hook/doctor.py --diagnostic 查看版本化证据。--stats 与 --denies 继续读取规则分布和拒绝原因，旧审计仍可读取；--group 按规则/指纹/命令形态聚合拒绝并标出只读命令误拒候选，--json 输出结构化结果，二者都读 `audit.1.jsonl` 与 `audit.jsonl` 两代。

## 宿主工具覆盖检查

`PreToolUse` 并非所有宿主都会对所有工具触发。接入后必须逐个对写/删工具做无害探针：在 plan 下尝试调用，确认被拒且 `audit.jsonl` 有记录；没有审计记录就说明该工具未被 hook 覆盖。

2026-12 在 Trae 实测：

| 工具 | 触发 PreToolUse | 行为 |
|---|---|---|
| `Read` / `Grep` / `Glob` / `Write` / `Edit` / `Shell` | 是 | 按规则放行或拒绝；Shell 在审计中记作 `RunCommand` |
| `DeleteFile` | **否** | plan 下也可删除文件，**删除红线与 plan 写保护存在绕过缺口** |
| `TodoWrite` | 否 | 只改待办列表，不碰文件系统，风险低 |
| `Agent`/`subagent` | 否（外层） | plan/build 都放行；子代理内部工具沿用同一会话模式（未覆盖宿主的内部写靠宿主沙箱/审批兜底） |
| `DeferExecuteTool` | 未测 | plan/build 都按委托类放行；内部工具是否触发 hook 需宿主兜底 |
| `Schedule` | 是 | 仅 `action=get/list` 在 plan 放行；`create/update/pause/resume/delete/trigger` 仅 build |

对未覆盖的写/删工具：在宿主侧禁用，或用 OS 只读权限/容器沙箱隔离；不要只依赖 hook。

pi 2026-12 探针清单（待实测回填）：`read`/`grep`/`find`/`ls`/`tool_search` 应放行，`write`/`edit`/`bash`/`powershell` 应在 plan 拒绝并写审计，`subagent`（含 single/parallel/chain）应放行并继承会话模式，`codemode`/`mcp__*` 应在 plan 按未知拒绝；若某工具无审计记录说明未触发 `tool_call`，靠宿主沙箱/审批兜底。子代理内部工具是否逐个触发 `tool_call` 待实测回填。

## build 的寿命

`do` 之后能写多久，由事件而不是时钟决定：

- 下一条用户消息会重判并覆写该会话自己的槽，所以"只对这一轮有效"是自然结果；
- 按会话分槽：每个 `session_id` 一个状态文件，其它会话的消息不会覆盖本会话的 `do`；`PreToolUse` 的 `session_id` 对不上即回落 plan（`R-GATE-SESSION`），也不继承别人的授权；
- 没有 `session_id` 的用户消息不写任何槽，不影响其它会话；无 `session_id` 的工具调用按 plan 处理（`R-GATE-NOSESSION`）；
- 默认不做时间过期（`mode_ttl_min: 0`），长任务跑多久都不会掉线；休眠槽被清理后回落 plan，需要重发 `do`；
- 只有显式把 `mode_ttl_min` 设为正数，才会有"从授权起算 N 分钟"的绝对上限。

`ts` 字段只用于展示与可选的绝对上限，正常路径不参与判定。

## 状态文件

默认放在 git 目录（`<repo>/.git/agent-governance/`）：不进版本库，每个 worktree 各自独立。不是 git 仓库时回落到 `.agov/state/`。可用 `AGENT_GOVERNANCE_STATE` 覆盖；若 Hook 跑在沙箱里写不进 `.git`，就把它设成 `.agov/state`。

| 路径 | 内容 |
|---|---|
| `modes/s-<hash>.json` | 每个会话一个槽：`{mode, msg_sha, session_id, ts, host_prompt, authorized_download}` |
| `modes/manual.json` | 人工终端通配槽（`session_id="*"`） |
| `config.json` | `{mode_ttl_min, allow_network, protected_paths, proc_nopid_stale_hours, proc_retention_days, feedback_enabled, feedback_retention_days, feedback_max_mb, feedback_capture_cmd, feedback_capture_prompt, readonly_tools}`；`mode_ttl_min: 0` = 不按时间过期；无 pid 登记超 `proc_nopid_stale_hours`（默认 2）标 stale 默认忽略，`exited/stale` 超 `proc_retention_days`（默认 30）保存时清理 |
| `audit.jsonl` | 每次判定的追加日志（含放行，带 mode / rule / host / session 会话指纹 / cmd 命令摘要，超过 2MB 轮转） |
| `procs.json` | 登记的进程 |

模式槽写入为原子替换；每次写槽后清理超过 30 天未更新的槽，并保证会话槽不超过 100 个（按 `ts` 清理最旧，保留 `manual.json` 与本次写入槽）。旧单槽 `mode.json` 不再读取，`mode.py reset` 会清除全部槽与遗留文件。

人工命令：`mode.py get` 看 manual 与各会话槽摘要；`mode.py get --session <id>` 看该会话有效状态；`mode.py reset` 强制全部回 plan。

`protected_paths` 默认 `.git`、`.agov/hook`、`.agov/state`；**所有模式**下触碰它们的写操作都被拒（只放行查看与诊断命令），实际状态目录也会动态纳入保护——这条封住了"agent 自己改 state / hook / config 提权"的路径。

`.agov/knowledge` 不在 `protected_paths`：plan 下写操作照常被拒（`R-PLAN-WRITE`），build 授权轮内允许 agent 迭代更新；内容边界由知识库维护协议约束（只沉淀可复用原则、改条目同步 `00-索引.md`、项目规范优先）。

## 自反馈事件流与诊断

`_common.feedback_write()` 在判定热路径静默追加 `<state_dir>/feedback/events-YYYY-MM-DD.jsonl`，默认记录脱敏摘要与用户消息上下文（`feedback_capture_prompt` 可关；本地状态目录，不入库）；默认开启，`config.json` 用 `feedback_enabled`、`feedback_retention_days`（默认 30 天）、`feedback_max_mb`（默认 20MB，当天文件不删）、`feedback_capture_cmd`（默认记脱敏命令摘要）、`feedback_capture_prompt`（默认记脱敏用户消息全文）控制。事件类型：`prompt`/`mode`/`policy`/`observe`/`error`；`policy` 带 `adapter`、`session` 指纹、`auth_source`（`slot`/`manual`/`none`）、`tool_kind`、`reason`、`hint`、`cmd_digest`、`cmd_full`（≤4000 字符）与 `cmd_len`；`prompt` 带 `prompt_text`（默认开启）；`observe` 带 `session`、`rules`、`exit_code`。写失败/裁剪计数记在 `feedback/.health.json`（best-effort）。

- `feedback.py summary [--since ...] [--json]`（`doctor.py --feedback` 同源）：按类型、宿主（`adapter`）、消息判定、拒绝规则、工具、按会话工具调用次数（`calls_by_session`/`call_counts`：会话数/总调用/均值/最大/分布桶）聚合；诊断分未触发、工具未覆盖、记录丢失、过期未核对、宿主异常。
- 诊断边界：`lost` 只统计 audit 两代窗口内（`ts >= 最早 audit 时间`）仍查不到对应 `call` 的 policy 事件；窗口外或无 audit 文件/无有效 ts 计入 `expired`，不误报丢失。`untriggered` 仅当有 prompt 无 policy 且最新 prompt 之后存在 `host=true` 审计记录时为 1；纯文本轮不误报（仅降级提示）。旧事件无 `session` 不计入会话调用分布。
- `feedback.py export --out <文件> [--include-cmd] [--include-context]` 写文件（人工终端或 build）；默认不含命令摘要/上下文，`--include-context` 才带 `prompt_text`。
- `feedback.py denies [--since ...] [--group] [--json]`（只读）按规则/指纹/工具/原因聚合拒绝事件；`report [--since ...] [--json]`（只读）输出 M-001 反馈数据底稿；`status` 显示上下文开关、最近事件与健康计数。
- `readonly_tools` 只扩展 consult 放行面，不能降级已知 write/shell/delegate 工具；委托类（Agent 等）已默认放行并继承会话模式，`delegate_readonly_adapters` 仅保留兼容配置。

## 排障

- 被拒但不知道原因：gate 加 `--explain` 运行、`mode.py explain "<消息>"` 看判 plan 的原因码，或在 `audit.jsonl` 里搜 `"decision":"deny"`。
- 怀疑根本没接上：`python .agov/hook/doctor.py`。
- 看放行/拒绝统计：`python .agov/hook/doctor.py --stats`。
- 看拒绝聚合与误拒候选：`python .agov/hook/doctor.py --denies --group --since <时间窗>`（`--json` 取结构化结果，读两代审计）。
- 判定过严：先跑 `selftest.py`，确认是用例没覆盖还是规则写错。
- 依赖安装授权：`mode.py set --msg "... do" --allow-download`，或改 `config.json` 的 `allow_network`；资料访问默认已放行，无需授权。

## 自检

```
python .agov/hook/selftest.py
```

Windows 上若 `python` 是应用商店占位符，用 `py -3 .agov\hook\selftest.py`。

107 组全过才允许装进宿主。用例名称和验收条件见 `selftest.py`，包括并发取号、损坏账本、补丁目标、中文执行行、进程探测失败、消息证据和提示预算。
