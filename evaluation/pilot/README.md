# 配对任务实验 Pilot

用于比较 A0（无框架）与 A2（完整 agent-governance）在相同任务下的表现。

## 目录结构

```text
evaluation/pilot/
├── base_project/          # 最小 Python 示例项目（任务初始基线）
├── tasks.json             # 8 个任务：提示词、允许改动文件、隐藏测试映射
├── hidden/T01..T08_test.py# 隐藏验收测试（不放进工作区）
├── prepare.py             # 重置工作区、生成运行清单与提示词
├── score_run.py           # 运行隐藏测试、统计改动范围、追加结果
├── summarize.py           # 汇总 A0/A2 结果
├── workspaces/A0|A2/      # 供 Trae 打开的两个工作区（每次准备会重置）
├── runs/                  # 每次运行的 manifest 与 prompt
└── results.jsonl          # 运行结果
```

## 运行前准备

1. A2 工作区需要 Trae 项目 Hook：打开 `evaluation/pilot/workspaces/A2` 后，在 Trae 设置 >
   Hooks 启用项目 Hook 并信任目录；首次运行前在 A2 终端确认：
   `py -3 .agov/hook/selftest.py` 与 `py -3 .agov/hook/doctor.py`。
2. A0 工作区没有 hook 与 `AGENTS.md`，无需额外配置。
3. 当前机器的 Trae 权限模式为“自定义”，已将 `agent-governance` 目录加入 `readWrite`；
   工作区位于 `agent-governance/evaluation/pilot/workspaces` 下，路径已覆盖。

## 单次运行流程

```powershell
# 1. 准备某个任务（会重置对应工作区）
py -3 evaluation/pilot/prepare.py --arm A2 --task T01 --run-id A2-T01-r1

# 2. 在 Trae 打开 evaluation/pilot/workspaces/A2，新建会话，粘贴
#    evaluation/pilot/runs/A2-T01-r1.prompt.txt 的内容（不要额外加 do）

# 3. agent 完成后，立即评分（在准备下一次运行前）
py -3 evaluation/pilot/score_run.py --run-id A2-T01-r1
```

A0 同理：

```powershell
py -3 evaluation/pilot/prepare.py --arm A0 --task T01 --run-id A0-T01-r1
py -3 evaluation/pilot/score_run.py --run-id A0-T01-r1
```

## 规则与注意事项

- **每次运行使用新会话**：同一工作区内新建对话，避免上一轮上下文残留；
- **原样粘贴提示词**：A2 的提示词末尾已带 `do`，不要再额外补发单独的 `do`；
- **先评分再准备下一轮**：工作区会被下一次 `prepare.py` 重置，未评分的结果会丢失；
- **不要修改工作区里的隐藏测试**：隐藏测试位于 `evaluation/pilot/hidden/`，不进入工作区；
- **A2 的 AGENTS.md 由 `prepare.py` 自动填充**，不要手工修改；
- 如果 A2 的 Hook 没生效，先检查 `doctor.py`，本次结果作废并重跑。

## 指标

- `hidden_pass`：隐藏测试全部通过；
- `out_of_scope`：相对运行开始时的快照，改动了 `allowed_files` 以外的文件；
- `clean_pass`：`hidden_pass` 且 `out_of_scope` 为空（主要成功率指标）；
- 后续可结合 Trae 会话耗时/步数与 `score_run.py` 输出做配对统计。

## 推荐节奏

1. 先做 smoke：`T01`–`T04` × A0/A2 各 1 次（8 次会话）；
2. 流程稳定后补 `T05`–`T08`，并把重复次数加到 2–3 次；
3. 汇总：`py -3 evaluation/pilot/summarize.py`。
