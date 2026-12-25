# agent-governance 后续路线与状态

更新：2026-12-23

## 本轮对照结果

执行 `py -3 evaluation/replay.py --target <项目目录>` 可用本仓库代码读取下游的 docs.db 与 export，不执行下游脚本或条目中的 verify。命令只报告文件差异、渲染所需 SELECT 次数和估算字符数。返回 0 表示一致，1 表示存在差异，2 表示无法回放。建议在下游已完成导出、没有并发编辑时对照。自定义网页模板也会造成 HTML 差异，需结合修改意图判断。

| 观察项 | 原始版本 7a3d529 | 本轮结果 |
|---|---:|---:|
| plan 固定提示字符 | 474 | 352 |
| build 固定提示字符 | 532 | 374 |
| fall 同一份 171 篇文档导出的 SELECT | 523 | 4 |
| 12 线程登记 36 项后可见条数，单次复现 | 3 | 36 |

两次导出使用同一个只读事务和同一查看页模板，分别写到临时目录。174 个文件只有索引字节不同，忽略待办相对天数后与 fall 现有导出一致。另用 48 个独立进程登记得到 48 个编号，对同一条记录并发关闭 8 次仅成功 1 次。并发调度有随机性，单次结果不代表长期丢失率。

按 fall 当前知识库和索引估算，排除本机挂起账本，常规 plan / build 为 652 / 674 字符，首轮为 935 / 957 字符。字符和查询数不能证明真实开发耗时下降。T-011 将继续记录同风险档任务的验证时间、工具调用、返工与漏检。运行中宿主的接线证据另见 T-003。

## 历史路线

| 编号 | 任务 | 优先级 | 状态 | 说明 / 证据 |
|---|---|---|---|---|
| P0-C | 修复 `do` 授权被其它会话消息覆盖 | P0 | 已完成并验证 | 状态改为按 `session_id` 分槽（`modes/`）+ 原子写 + 有界清理（30 天/100 槽）；新增 selftest 44–46，46/46 |
| P0-A | Trae `deleteToolApproval` 兜底 `DeleteFile` | P0 | 已完成并验证 | `global.json` 切自定义、`deleteToolApproval: true`；实测删除弹确认框并记入 `report.md` 与 `references/05-Trae权限兜底.md` |
| P0-B | Windows ACL / 目录只读隔离 | P0 | 不采用 | 用户决定不做（视作“给电脑文件上锁”，无必要） |
| P1 | 补测 `DeferExecuteTool` | P1 | 已完成探测 | 外层不被 Hook 覆盖；`Exec` 内无 `Write`，无本地写绕过；有副作用的 MCP/桌面/浏览器工具需 `mcpToolApproval` 或 `mcpRules` 限制并记为已知限制 |
| P1 | 配对任务实验（A0 vs A2） | P1 | 首轮 pilot 已完成 | 8 任务 × A0/A2 各 1 次：两组均隐藏测试 8/8、clean_pass 8/8、越界改动 0；T06-r1 因题目歧义作废并以 r2 重跑通过。下一步：增加重复次数（2–3 次）、更难/真实任务、耗时与 token 采集 |
| P2 | 本仓库根 `AGENTS.md` + 本地 `tools/ci.py` | P2 | 已完成 | `py -3 tools/ci.py` 通过：自检、AGENTS 形态、打包哈希、临时安装验证 |
| P2 | 通用/可复用知识库模块 `.agov/knowledge` | P2 | 已完成并验证 | 骨架含 `README.md`、`_template/{00-使用说明,00-索引}.md`；`AGENTS.md.template` 增加固定「知识库」章节；`install.py` 随 `.agov/` 复制；`verify.py` 校验骨架/库结构与 AGENTS 章节（15/15）；`py -3 tools/ci.py` 通过 |
| P2 | 云端 CI 平台（GitHub/GitLab 等） | P2 | 待办 | 用户决定暂缓，后续评估见 T-005 |
| P2 | 以 fall 作为迭代验证场 | P2 | 持续 | 模板、校验或文档资产改动后，先对照 fall 的实际 `AGENTS.md`、`.agov/docs` 与知识库试跑，再打包发布；通用做法已写入 `使用说明书` §7.4 |

## 2026-12-24 外部评审采纳（D-037）

| 编号 | 事项 | 优先级 | 状态 | 说明 / 证据 |
|---|---|---|---|---|
| P0-1 | `mode.classify` 结构性修复 + `explain` 原因码 | P0 | 已完成 | 词内撇号豁免、独立执行行去动词白名单、英文否定任意位置拦截；新增 `explain` 只读子命令与注入原因；selftest 104→107 |
| P1 | view 生成物去跟踪 + 占位符回填/位置解析 + ci `--strict` | P1 | 已完成 | `.agov/view` 本地派生不入库；install 回填相对路径；`_paths` 支持 `--skill-dir`/`AGENT_GOVERNANCE_SKILL_DIR`；`tools/ci.py` 知识库 `--strict` |
| P2 | 注入分层 + 自举/升级人工终端契约 + 平台小补丁 | P2 | 已完成 | plan 按消息分层、build 恒全量；契约入 7 份文件并由 `check_consistency` 守卫；`.gitattributes`、`ai_doc` errors=replace、doctor 宿主覆盖提醒 |
