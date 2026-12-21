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
| `mode.py` | 末词判定、写会话槽、首轮 brief 摘要与每次消息的 `triggers.json` 触发摘要注入（`UserPromptSubmit`）；触发摘要委托 `trigger_digest.py`；`hint` 为可注入短约束，`note` 仅人读不注入；上下文含改动判定协议（触发条件/结构判定四格/边界矩阵）、问答确认≠授权、挂起摘要、固定外搜提醒（约 80 字）、验证分级提醒（D/T0–T3、按档通过即停、失败归类）与交付可见性提醒（声称界面/编辑器可见须核对入口可达与目标可见） | 用户消息到达时 |
| `trigger_digest.py` | 触发摘要单一预算渲染器（mode/doctor/check_knowledge 共用）：固定骨架（全部库 id + 精简尾注）后按优先级分配预算，hint 均衡水位分配（完整/截断 `…`/极少预算时显式省略并记录），再填 scope/actions/entry；返回 `text` 与 hint 覆盖元数据 | 被 mode/doctor/check_knowledge import |
| `pending.py` | 会话挂起账本（状态目录 `pending.jsonl`）：遗留项/延后取舍/占位/限制/上游框架缺陷/被阻塞验证；plan 可用 `add`/`list`，`resolve`/`drop` 仅 build；摘要预算内优先全文，放不下改全部 `P-xxx[kind]` 短标签不丢编号 | 发现遗留/阻塞项或收尾时 |
| `cmd_policy.py` | 命令分析：委托 `shell_lex` 分段/分词/重定向，动词 → 能力（read/write/delete/state/exec/eval/unknown）与写/删目标 | 被 gate / fs_guard import |
| `gate.py` | 总闸：mode + 工具 + 命令能力 | 每次工具调用前 |
| `fs_guard.py` | 删除红线：只允许显式点名具体文件（可一次多个，禁目录/通配/递归/受保护） | 被 gate 调用 |
| `net_guard.py` | 下载与依赖拉取红线 | 被 gate 调用 |
| `script_effects.py` | 治理脚本效果单一真源（子命令/写面/选项解析/脚本身份） | 被 cmd_policy 调用 |
| `proc_guard.py` | 长时进程登记与残留检查（running/exited/stale 状态机） | 被 gate 调用 / 收尾时手动 |
| `selftest.py` | 96 组边界用例回归（含 Codex 宿主适配组） | 安装前、改动后 |
| `doctor.py` | 安装自检：hook 是否真被调用、规则指纹、实际触发摘要（档位/长度/hint 完整/截断/省略/文本）、挂起项（含陈旧）、审计 `--stats`/`--denies`/`--since`/`--rules`（只读，不写状态） | 装完、怀疑没生效、复盘反馈时 |
| `sqlite_ro.py` | 受控只读 sqlite 查询（URI `mode=ro` + `query_only` + authorizer 仅允许读；单条 SQL、拒绝点命令与写函数、行数上限）；plan/build 只读放行 | 需要只读取数时（替代直接 `sqlite3`） |

## 判定顺序

1. 事件里没有工具名 → 拒绝（`R-GATE-NOEVENT`）。
2. 只读工具 → 放行。带动作语义的宿主工具（如 `Schedule`）只放行白名单 action（`get`/`list`），其余按写工具；动作缺失按未知处理。
3. 命令分析（`cmd_policy.analyze`）：按引号感知分段，剥离重定向与空设备（`/dev/null`、`nul`），得到每段能力：
   - `read`：只读动词/子命令（文件查看、git 只读子命令、PowerShell 只读 cmdlet、白名单治理脚本等）；
   - `write`：显式写/变更命令、写向真实文件的重定向、只读动词的写出口（`sort -o`、`uniq <in> <out>`、`xxd in outfile`、`git --output`）；
   - `delete`：删除类动词；
   - `state`：治理脚本写状态/改模式或执行条目命令（`mode.py set/reset`、`proc_guard check/record/clear`、`ai_doc check --verify`）；
   - `exec`：任意脚本与解释器（`python -c`、未知 `-m` 模块、自定义脚本、`sh -c` 等）；
   - `eval`：含 `$(`、反引号、`<(`、`>(` 等命令替换；
   - `unknown`：其他；引号未闭合直接判为解析失败（fail-closed）。
4. 状态写判定（所有模式）：命中 `state` 段即拒（`R-STATE-WRITE`），状态与条目 verify 只由宿主事件、人工终端或 CI 管理。
5. 未解析写目标判定：`write` 段的写目标含变量动态展开、通配或命令替换时拒（`R-UNRESOLVED-TARGET`）；同命令内 `VAR=字面量` / PowerShell `$var = 字面量` 可静态传播。
6. 受保护路径判定（所有模式）：只读段永远放行；`write`/`delete` 段只看声明或解析出的真实写入/删除/移动目标；`exec`/`eval`/`unknown` 段看命令里的路径参数（build 下 `exec`/`eval` 另做行内路径字样兜底）。路径按 realpath 比较，覆盖 `..`、反斜杠、盘符、大小写、8.3 短名与符号链接/junction。命中即拒（`R-PLAN-PROTECTED` / `R-PROTECTED`）。`protected_paths` 配置优先：即使对白名单脚本，真实写目标落在受保护范围仍拒。plan 下含控制流（`for/while/if` 等）的命令先归因 `R-PLAN-SHELL`（控制流提示），不再被循环头/体里的路径字样误判 `R-PLAN-PROTECTED`；build 下仍保留受保护路径 token 兜底。
6b. git 策略（所有模式）：`git push` 拒绝（`R-GIT-PUSH`）；`git remote add/remove/rm/rename/set-url/set-branches/set-head/prune` 拒绝（`R-GIT-REMOTE`）；`git reset`、`git checkout/restore/switch`（`-b`/`-c` 创建分支豁免）、`git stash`（`list`/`show` 豁免）、`git apply/merge/rebase/cherry-pick/revert/clean/am` 拒绝（`R-GIT-REWRITE`）；powershell/cmd 包装段做同样规则的字符串兜底。`git add`/`git commit` 等本地操作在 build 放行。
7. plan 模式下：
   - 写类工具 → 拒绝（`R-PLAN-WRITE`）；
   - 已知写命令（gradle/git 写/pip/curl 等）→ 拒绝（`R-PLAN-CMD`）；
   - shell 命令：任一分段不是 `read` 即拒（`R-PLAN-SHELL`），并按能力给定向提示（`ai_doc.py` 提示改用 `--read-only`，控制流提示拆成单条只读命令，任意脚本提示属设计限制、需 `do` 进入 build）；控制流先于受保护路径归因，循环内只读动词（`cmp`/`diff`）也按控制流拒绝；
   - 未知工具 → 拒绝（`R-PLAN-UNKNOWN`）。
8. 删除红线、网络红线（与模式无关）。
9. 登记长时进程，放行。

所有拒绝的 hint 末尾附统一动作：被拒即停，不拆命令、不换工具/语言重试，给方案或请用户以 `do` 授权。

只读能力表在 `cmd_policy.py`（`READ_SIMPLE`，含 `netstat` 等本机只读诊断命令；`GIT_READ_SUBCMDS`），治理脚本效果统一在 `script_effects.py`（单一真源）；要放开某条命令，改那里并补一条 selftest 用例。引号/转义语义只在 `shell_lex.py` 判定：单引号内与 `\$` 是字面量，`\\$VAR` 仍展开，通配 `*?` 只在 bare 生效（Windows 风格删除动词对引号内通配仍保守拒绝），引号内 `$(...)`/反引号是字面量。
治理脚本按“子命令 + 参数实例”声明效果（选项重复取最后值、`allow_abbrev=False`）：
- `ai_doc.py`：`--read-only` + 只读子命令（含 `brief`）为 `read`；`new/edit/set/link/import-md/load/backup/dump/export` 与普通 `search/get/list/graph/brief/check` 按声明的写面判定（`dump --out`、`export --out` 取参数实例落点；`--from-file/--in/--dir` 是读输入）；`check --verify` 会执行条目命令，归 `state`；`-h/--help` 放行；
- `mode.py`：仅 `get`/`classify`/`--help` 放行，`set/reset` 为 `state`；
- `pending.py`：`add`/`list` 为 `read`（仅追加独立挂起账本，plan 可用）；`resolve`/`drop` 为 `write` 且声明目标为空（仅 build 放行）；其他子命令 `exec`；`-h/--help` 放行；
- `proc_guard.py`：仅 `check --read-only`（可带 `--ignore-stale`）放行，`check`/`record`/`clear` 为 `state`；
- `doctor.py`、`sqlite_ro.py`、`selftest.py`、`agent/docs/selftest_docs.py`、`scripts/verify.py`、`scripts/check_knowledge.py`：诊断/受控只读脚本，`read` 且无写盘副作用；`-h/--help` 放行；直接 `sqlite3` 不在只读表（CLI 点命令、`-cmd`、`writefile()`、多语句无法静态约束），plan 下拒绝并提示改用 `sqlite_ro.py`；
- `scripts/install.py`：`--dry-run`/`--help` 为 `read`；其余按 `--target`、`--only`、`--host` 声明写面，`--target .` 或 `--only hook` 写 `agent/hook` 命中受保护；`--only docs` 在 build 放行；缺/动态 target 走 `R-UNRESOLVED-TARGET`；
- 脚本路径/`python -m` 模块只认仓库内规范脚本（或带产品签名的分发脚本），仓库外同名脚本、影子模块、符号链接别名不冒充；未知脚本、`python -c`、未知 `-m` 模块、裸解释器维持全量 token 扫描与行内字样兜底（fail-closed）。
- PowerShell `-Command` / `-c` 包装器：内层脚本交给同一 `analyze()` 解析，仅当内层全部分段为 `read`、不含命令替换且不嵌套 `powershell/pwsh` 时判 `read`；内层含写/删/未知、`-EncodedCommand`、`-File` 等维持 `exec`（build 下受保护路径的行内扫描保留）。
- POSIX shell / cmd 包装器（Codex 常见 `bash -lc "…"`、`sh -c …`、`cmd /c …`）：同样解包后交回 `analyze()`，仅内层全只读才判 `read`；脚本文件、`-s`、裸解释器、`cmd /k` 与嵌套包装器维持 `exec`。不解包会让 plan 下所有只读命令被拒，闸门等于失效。
- 补丁式写工具（Codex `apply_patch`）：从补丁文本的 `*** Add|Update|Delete File:` 与 `*** Move to:` 取真实写/删目标，按目标判定受保护路径与删除红线；只对名字含 `patch` 的工具生效，`Write/Edit` 正文里出现补丁文本不算目标。

`audit.jsonl` 的 `cmd` 摘要写入前会脱敏（`token/password/secret/api-key`、URL 查询参数、`Authorization`/`Bearer` 值 → `***`），再截断 200 字符，并记录 `cmd_len`（原始长度，判断是否截断）；`reason` 写入前同样脱敏（≤300）。每条记录带 `rules` 规则层指纹（`agent/hook/*.py` 内容哈希前 12 位），与 `doctor` 输出的「规则指纹」比对可区分升级前旧记录与当前规则层缺陷；`cmd` 是摘要不是完整命令日志，拒绝复核依赖 `reason` 里的决定性目标/片段。复盘用 `doctor.py --stats [--since TS] [--rules 指纹]`（含按规则/规则指纹分布）与 `doctor.py --denies [--since TS] [--rules 指纹] [--last N]`；默认输出列出挂起项数量、陈旧项（>7 天）与前 5 条。
静态命令解析的已知边界：here-doc/here-string、PowerShell 脚本块、变量间接拼接等无法完全静态判定，按 fail-closed 处理或受限于字符串扫描；对抗式绕过请用 OS/容器沙箱。
`ai_doc.py` 在 plan 下只放行 `--read-only` 形式；非 `--read-only` 的只读子命令在 build 放行。
`scripts/verify.py`、`scripts/check_knowledge.py` 属诊断脚本，放行；`python -c`、任意自定义脚本、`sh -c` 不静态判定为只读（设计拒绝，需进入 build）。
网络红线对仅指向本机回环（`127.0.0.1`、`localhost`、`::1`）的 HTTP 客户端命令放行（仅非 plan 且非依赖安装）；含 `@` 的伪装与外网目标照常拒绝。
删除红线按分段解析：一次可点名多个具体文件；禁止目录、通配符、递归、受保护路径；重定向（如 `2>/dev/null`）与后续 `; ls dir` 不再影响删除目标判定。

**plan 是单向门**：`mode.py` 本身在受保护路径里，agent 在 plan 与 build 下都无法改动治理文件。出口只有两个——用户下一条以 `do`（或 `/do`）结尾的消息（`UserPromptSubmit` 重设），或人工在终端执行 `mode.py set`（会写成通配会话 `*`）。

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
          { "type": "command", "command": "python agent/hook/gate.py" }
        ]
      }
    ]
  }
}
```

若要用 Claude Code 的结构化协议（stdout JSON、exit 0），加 `--emit claude`。两种都不支持时以退出码模式为准。

**Codex**（项目级 `.codex/hooks.json`，本仓库已带一份 `assets/hooks/codex.json` 的同款）：`PreToolUse` 与 `UserPromptSubmit` 都指向同一条命令，命令写成 `AGENT_KIT_HOST=1 py -3 agent/hook/gate.py`（Windows PowerShell/cmd 换成 `$env:AGENT_KIT_HOST='1'; py -3 …`）。两条额外要求：**必须用 `/hooks` 信任**，命令串改动（哈希变化）会让信任失效并静默跳过；只支持带 hooks 的 Codex 版本。

**Trae**（项目级 `.trae/hooks.json`，本仓库已带一份）：

```json
{
  "version": 1,
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command",
                     "command": "$env:AGENT_KIT_HOST='1'; py -3 agent/hook/mode.py set --stdin-json",
                     "timeout": 10 } ] }
    ],
    "PreToolUse": [
      { "matcher": "*",
        "hooks": [ { "type": "command",
                     "command": "$env:AGENT_KIT_HOST='1'; py -3 agent/hook/gate.py",
                     "timeout": 10 } ] }
    ]
  }
}
```

两条硬要求：

- **两个事件都要接**。只接 `PreToolUse` 时，一旦 agent 自己调过 `mode.py set`，上一轮的 build 会一直生效，直到状态被覆盖；`UserPromptSubmit` 负责让每条新消息重新判定。
- **文件写了不等于生效**：还要在 设置 > Hooks 里启用项目 Hook 并信任目录；否则配置不会执行。排障看 输出 面板的 `Agent Hooks` 日志。
- 上面的命令是 PowerShell 语法（Windows）。macOS/Linux 把 `$env:AGENT_KIT_HOST='1';` 换成 `AGENT_KIT_HOST=1`，`py -3` 换成 `python3`。

**所有宿主通用的一条**：如果宿主没有用户消息事件，就只能由 agent 主动调 `mode.py set`——**这时闸门强度取决于 agent 是否照做，不构成强制**。默认不按时间过期，也就是漏调会一直沿用上一次判定。要兜底有两条路：接上消息事件，或把 `config.json` 的 `mode_ttl_min` 设成正数启用绝对上限。

## 宿主工具覆盖检查

`PreToolUse` 并非所有宿主都会对所有工具触发。接入后必须逐个对写/删工具做无害探针：在 plan 下尝试调用，确认被拒且 `audit.jsonl` 有记录；没有审计记录就说明该工具未被 hook 覆盖。

2026-12 在 Trae 实测：

| 工具 | 触发 PreToolUse | 行为 |
|---|---|---|
| `Read` / `Grep` / `Glob` / `Write` / `Edit` / `Shell` | 是 | 按规则放行或拒绝；Shell 在审计中记作 `RunCommand` |
| `DeleteFile` | **否** | plan 下也可删除文件，**删除红线与 plan 写保护存在绕过缺口** |
| `TodoWrite` | 否 | 只改待办列表，不碰文件系统，风险低 |
| `Agent` | 否（外层） | 可启动子代理；子代理内部的 `Write` 等工具仍会触发 hook 并被拒 |
| `DeferExecuteTool` | 未测 | plan 下 gate 拒绝；build 下可委托延迟工具，需限制其文件写类 MCP |
| `Schedule` | 是 | 仅 `action=get/list` 在 plan 放行；`create/update/pause/resume/delete/trigger` 仅 build |

对未覆盖的写/删工具：在宿主侧禁用，或用 OS 只读权限/容器沙箱隔离；不要只依赖 hook。

## build 的寿命

`do` 之后能写多久，由事件而不是时钟决定：

- 下一条用户消息会重判并覆写该会话自己的槽，所以"只对这一轮有效"是自然结果；
- 按会话分槽：每个 `session_id` 一个状态文件，其它会话的消息不会覆盖本会话的 `do`；`PreToolUse` 的 `session_id` 对不上即回落 plan（`R-GATE-SESSION`），也不继承别人的授权；
- 没有 `session_id` 的用户消息不写任何槽，不影响其它会话；无 `session_id` 的工具调用按 plan 处理（`R-GATE-NOSESSION`）；
- 默认不做时间过期（`mode_ttl_min: 0`），长任务跑多久都不会掉线；休眠槽被清理后回落 plan，需要重发 `do`；
- 只有显式把 `mode_ttl_min` 设为正数，才会有"从授权起算 N 分钟"的绝对上限。

`ts` 字段只用于展示与可选的绝对上限，正常路径不参与判定。

## 状态文件

默认放在 git 目录（`<repo>/.git/agent-kit/`）：不进版本库，每个 worktree 各自独立。不是 git 仓库时回落到 `agent/state/`。可用 `AGENT_KIT_STATE` 覆盖；若 Hook 跑在沙箱里写不进 `.git`，就把它设成 `agent/state`。

| 路径 | 内容 |
|---|---|
| `modes/s-<hash>.json` | 每个会话一个槽：`{mode, msg_sha, session_id, ts, tail, authorized_download}` |
| `modes/manual.json` | 人工终端通配槽（`session_id="*"`） |
| `config.json` | `{mode_ttl_min, allow_network, protected_paths, proc_nopid_stale_hours, proc_retention_days}`；`mode_ttl_min: 0` = 不按时间过期；无 pid 登记超 `proc_nopid_stale_hours`（默认 2）标 stale 默认忽略，`exited/stale` 超 `proc_retention_days`（默认 30）保存时清理 |
| `audit.jsonl` | 每次判定的追加日志（含放行，带 mode / rule / host / session 会话指纹 / cmd 命令摘要，超过 2MB 轮转） |
| `procs.json` | 登记的进程 |

模式槽写入为原子替换；每次写槽后清理超过 30 天未更新的槽，并保证会话槽不超过 100 个（按 `ts` 清理最旧，保留 `manual.json` 与本次写入槽）。旧单槽 `mode.json` 不再读取，`mode.py reset` 会清除全部槽与遗留文件。

人工命令：`mode.py get` 看 manual 与各会话槽摘要；`mode.py get --session <id>` 看该会话有效状态；`mode.py reset` 强制全部回 plan。

`protected_paths` 默认 `.git`、`agent/hook`、`agent/state`；**所有模式**下触碰它们的写操作都被拒（只放行查看与诊断命令），实际状态目录也会动态纳入保护——这条封住了"agent 自己改 state / hook / config 提权"的路径。

`agent/knowledge` 不在 `protected_paths`：plan 下写操作照常被拒（`R-PLAN-WRITE`），build 授权轮内允许 agent 迭代更新；内容边界由知识库维护协议约束（只沉淀可复用原则、改条目同步 `00-索引.md`、项目规范优先）。

## 排障

- 被拒但不知道原因：加 `--explain` 运行，或在 `audit.jsonl` 里搜 `"decision":"deny"`。
- 怀疑根本没接上：`python agent/hook/doctor.py`。
- 看放行/拒绝统计：`python agent/hook/doctor.py --stats`。
- 判定过严：先跑 `selftest.py`，确认是用例没覆盖还是规则写错。
- 临时放开网络：`mode.py set --msg "... do" --allow-download`，或改 `config.json` 的 `allow_network`。

## 自检

```
python agent/hook/selftest.py
```

Windows 上若 `python` 是应用商店占位符，用 `py -3 agent\hook\selftest.py`。

96 组全过才允许装进宿主。覆盖：在既有 79 组基础上新增交付可见性注入（build 上下文含交付可见性/入口可达/目标可见、API 200≠可见）与验证分级与停止条件注入（验证档/停止条件/通过即停与失败归类）；此前包含触发摘要统一预算渲染（6 库 16–26 字长 hint 不静默丢弃/可截断带 `…`/元数据守恒、库数×hint 长度矩阵不丢库不超预算、极端骨架 over_budget 显式省略）与改动判定协议注入（触发条件/结构判定四格/边界矩阵/happy path 提醒）（用例总数 79，后续扩至 82）；此前包含触发清单 `hint` 注入与 `note` 不注入、`sqlite_ro.py` 只读查询拒绝写 SQL/PRAGMA/ATTACH/多语句/点命令/写函数及 plan 白名单与直接 `sqlite3` 提示、doctor `--since`/`--denies`/指纹统计/挂起项展示与 pending 摘要无损短标签、引号/转义词法（转义 `$` 与单引号/引号内字面量、活跃变量/命令替换/通配边界、受保护路径仍拒、引号内重定向往返）、`netstat` 只读诊断管道放行与写重定向/未知命令拒绝、audit 规则指纹与 `cmd_len`/`reason` 脱敏断言、会话挂起账本（plan 可 add/list、resolve/drop 仅 build、编号/长度/未知子命令边界、上下文原则词/挂起摘要/问答确认≠授权注入）、触发摘要 L2 带短 scope 关键词、非 shell 工具 `script` 字段不按命令解析与 BrowserEvaluate 只读放行、plan 只读控制流归因（`R-PLAN-SHELL`）与 build 受保护兜底、`install.py --only hook --force` 同步 `CHANGELOG.md`、触发摘要 L1/L2 标注 `actions` 需自查断言；更早包含 git 推送/远端变更/整仓还原全模式拦截与 build 下本地 commit、只读子命令放行断言、`triggers.json` 摘要生成/截断/缺失与每次用户消息注入、PowerShell `-Command` 内层只读语义与会话首轮 brief 摘要注入、只读 `date`/`get-date` 与 plan/build 上下文复述对齐提醒；其余包括治理脚本只读动作/状态写、ai_doc 写目标与自由文本分离/`--out` 越界与动态目标拒绝、只读动词写出口与常量传播/动态目标 fail-closed、plan 控制流提示与赋值/只读管道放行、Schedule 只读 action、受保护路径解析、proc_guard 状态机（stale/待确认/坏记录/选择性清理/只读契约）、install.py 写面声明（hook 受保护、docs/knowledge/dry-run 放行、重复选项与缩写）、`-m` 模块调用与脚本身份（规范模块生效、影子模块与仓库外同名脚本 fail-closed）；原有覆盖包括末词闸门与 `/do`、成对中文引号、Windows 路径写法、Shell 复合只读命令与 PowerShell 输出命令、非文件写工具 plan 放行与 Agent/DeferExecuteTool 拒绝、中文句读分隔与英文问句防空转、尾标点与大写、否定与代码块、plan 下写文件/构建命令/git 写/安装下载、plan 下未知工具、plan 下受保护路径、plan 下只读命令放行、plan 下只读看源码、plan 下诊断脚本、plan 下 shell 写操作、管道/命令替换绕过、单 `&` 与引号内管道、git 只读子命令收紧、PowerShell 只读 cmdlet、删除单文件/目录/通配/递归、三种删除写法、授权下载与跨会话失效、未绑定会话回落 plan、build 下治理文件只读、状态缺失、长任务不因时间过期、换会话不继承授权、下载授权不被新消息撤销、只读工具精确白名单、空事件拒绝、内部异常 fail-closed、进程残留判定、审计字段、放行审计心跳、`.github` 不被误伤、宿主 stdin JSON 取原话、Trae 标准工具名映射、ai_doc 只读标记、跨会话授权互不覆盖、无会话消息不落盘与人工通配、会话槽有界清理、本机回环 HTTP 豁免、proc_guard 只读检查、audit 会话指纹与命令摘要、受保护路径按目标判定（`.git` 只读放行/真实写入仍拒/行内代码兜底/只读重定向放行）、任意执行 plan 设计拒绝、删除按分段与显式目标判定（复合命令不误伤/多文件点名允许/通配递归仍拒）、cd 目录跟踪、find -delete/-exec 拒绝、行内字符串拼接兜底、diff/cmp 等只读动词与引号内重定向/空设备/heredoc/赋值边界、audit 命令摘要脱敏。
