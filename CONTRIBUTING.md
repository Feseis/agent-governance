# 贡献指南

欢迎提交 issue 和 PR。本仓库是 agent-governance 的唯一开发地，产物由 `tools/package.py` 单向生成。

## 开发约定

- 只用 Python 标准库 + SQLite，不引入第三方依赖；
- 规则层 `.agov/hook/`、文档资产 `.agov/docs/`、模板与文档在 `skill/` 与 `docs/`；
- 规则层（`.agov/hook`、`.agov/state`）对 agent 只读，修改由人工终端应用；
- 改规则层后同步更新 `.agov/hook/selftest.py` 用例数与文档中的计数；
- 改模板、校验或文档资产后，在 `skill/CHANGELOG.md` 顶部补一条（改了什么 / 升级动作 / 验证命令）；
- 文档真源在 `.agov/docs`，用 `ai_doc.py` 读写，提交前同步 `dump` 与 `export`；
- 不提交 `.agov/docs/docs.db`、`.agov/state/`、备份或密钥。

## 提交前检查

```powershell
py -3 tools/ci.py
```

该命令包含 hook 自检、文档回归、协议一致性、知识库校验、打包哈希与临时安装验证；全过再提交。

## 提交 PR

- 说明改了什么、为什么、验证结果；
- 涉及规则层/模板/文档时，按 `skill/references/03-文档资产.md`「协议同步清单」同步相关文件；
- 自动 commit 后直接 push（build 授权轮内）；推送失败不 force/rebase/改 remote，只报告；force、改 remote、整仓还原与发布仍由维护者在人工终端执行。
