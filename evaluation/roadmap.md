# agent-kit 后续路线与状态

更新：2026-12-16

| 编号 | 任务 | 优先级 | 状态 | 说明 / 证据 |
|---|---|---|---|---|
| P0-C | 修复 `do` 授权被其它会话消息覆盖 | P0 | 已完成并验证 | 状态改为按 `session_id` 分槽（`modes/`）+ 原子写 + 有界清理（30 天/100 槽）；新增 selftest 44–46，46/46 |
| P0-A | Trae `deleteToolApproval` 兜底 `DeleteFile` | P0 | 已完成并验证 | `global.json` 切自定义、`deleteToolApproval: true`；实测删除弹确认框并记入 `report.md` 与 `references/05-Trae权限兜底.md` |
| P0-B | Windows ACL / 目录只读隔离 | P0 | 不采用 | 用户决定不做（视作“给电脑文件上锁”，无必要） |
| P1 | 补测 `DeferExecuteTool` | P1 | 已完成探测 | 外层不被 Hook 覆盖；`Exec` 内无 `Write`，无本地写绕过；有副作用的 MCP/桌面/浏览器工具需 `mcpToolApproval` 或 `mcpRules` 限制并记为已知限制 |
| P1 | 配对任务实验（A0 vs A2） | P1 | 首轮 pilot 已完成 | 8 任务 × A0/A2 各 1 次：两组均隐藏测试 8/8、clean_pass 8/8、越界改动 0；T06-r1 因题目歧义作废并以 r2 重跑通过。下一步：增加重复次数（2–3 次）、更难/真实任务、耗时与 token 采集 |
| P2 | 本仓库根 `AGENTS.md` + 本地 `tools/ci.py` | P2 | 已完成 | `py -3 tools/ci.py` 通过：自检、AGENTS 形态、打包哈希、临时安装验证 |
| P2 | 通用/可复用知识库模块 `agent/knowledge` | P2 | 已完成并验证 | 骨架含 `README.md`、`_template/{00-使用说明,00-索引}.md`；`AGENTS.md.template` 增加固定「知识库」章节；`install.py` 随 `agent/` 复制；`verify.py` 校验骨架/库结构与 AGENTS 章节（15/15）；`py -3 tools/ci.py` 通过 |
| P2 | 云端 CI 平台（GitHub/GitLab 等） | P2 | 待办 | 用户决定暂缓；仓库尚未接远端 |
| P2 | 以 fall 作为迭代验证场 | P2 | 持续 | 模板、校验或文档资产改动后，先对照 fall 的实际 `AGENTS.md`、`agent/docs` 与知识库试跑，再打包发布；通用做法已写入 `使用说明书` §7.4 |
