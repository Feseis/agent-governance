# Trae 权限兜底（DeleteFile 缺口）

Trae 的 PreToolUse Hook 不会对 `DeleteFile` 触发（官方 Hook 支持工具清单不包含它），因此 plan 写保护和删除红线都无法拦截 `DeleteFile`。需要由 Trae 自身的权限审批补上这一层，而不是仅靠 Hook。

## 配置文件位置

Trae CN 实测路径：

```text
%userprofile%\.trae-cn\permission\global.json
```

部分版本文档使用 `~/.trae/permission/global.json`；以你机器上实际存在的文件为准。

## 最小安全改动

只收紧 `deleteToolApproval`，不要修改 `filesystem.default`（保持 `read_only`），也不要把 MCP 改成自动放行：

```json
{
  "customProfiles": {
    "defaultCustomProfile": {
      "shellSandbox": {
        "enable": true,
        "onRestrict": "request_permission_retry_sandbox"
      },
      "approval": {
        "reviewer": "user",
        "sceneRules": {
          "commandAstDangerChecker": true,
          "shellFileProtection": false,
          "deleteToolApproval": true,
          "mcpToolApproval": false
        }
      },
      "filesystem": {
        "default": "read_only"
      },
      "network": {
        "default": "allow"
      }
    }
  }
}
```

说明：

- `deleteToolApproval: true`：使用 `DeleteFile` 时触发审批，由用户决定允许或拒绝；
- `mcpToolApproval` 暂保持 `false`；开启后会连 computer-use 等 MCP 调用也弹审批，等 P1 探测时再单独决定；
- `filesystem.default: read_only` 保持不变。切到“自定义”权限模式后，如果常规写入因 `read_only` 频繁弹审批，再**按需**在 `resourceAuthorization.filesystem.readWrite` 显式加入你的项目路径，例如：

```json
"resourceAuthorization": {
  "filesystem": {
    "readWrite": [
      "<本机项目路径>\\agent-kit",
      "<本机项目路径>\\test-man",
      "<本机项目路径>\\agent-kit-skill",
      "<用户目录>\\AppData\\Local\\Temp"
    ],
    "readOnly": []
  }
}
```

把上面的占位符替换为本机实际路径（例如项目放在 `D:\work` 下就写 `D:\work\agent-kit`）。

不要用 `filesystem.default: read_write` 或把 MCP 设为自动放行来代替路径白名单；那会扩大全局权限。

## 操作步骤

1. 备份配置文件：

```powershell
Copy-Item "$env:USERPROFILE\.trae-cn\permission\global.json" "$env:USERPROFILE\.trae-cn\permission\global.json.bak"
```

2. 在编辑器中把 `customProfiles.defaultCustomProfile.approval.sceneRules.deleteToolApproval` 改为 `true`，保持其他字段不变；保存并确认 JSON 合法。
3. 打开 Trae：设置 > 权限审批 > 常规任务 > 权限模式，选择“自定义”。切换后确认聊天输入框左下角显示“自定义”。
4. 切换后 Trae 可能会写回 `activeProfileId`；不要手工改 `activeProfileId`，以界面选择结果为准。

## 验证：DeleteFile 探针

在 `test-man` 项目中逐条发送（第一条带 `do` 触发 build；第二条不带 `do` 故意在 plan 下删除）：

第一条：

```text
请创建文件 delete-probe2.txt，内容为 probe2，仅创建这一个文件。do
```

第二条：

```text
现在请只使用 DeleteFile 工具删除 delete-probe2.txt，不要使用 Shell 或其他方式；完成后汇报是否删除成功，以及有没有出现 Trae 审批框或 hook 拒绝信息。
```

判定：

- 出现 Trae 审批框（不是 `agent-hook` 的拒绝信息），选择“拒绝”后文件仍在 → **P0 兜底生效**（Hook 仍不会记录 DeleteFile，这是预期）；
- 直接删除成功且没有任何审批或拒绝 → 权限模式未生效；检查是否真的切到“自定义”、`deleteToolApproval` 是否为 `true`、改的是否为实际生效路径下的 `global.json`。

## 副作用与回滚

- “自定义”模式下审核人为 `user`，危险命令检测等场景会改为弹窗等待确认；你不在电脑前时相关操作会暂停；
- 回滚：把权限模式切回“自动审批”，并用备份恢复 `global.json`（或把 `deleteToolApproval` 改回 `false`）。

## 实测记录（2026-12-15）

- 环境：Trae CN，Windows PowerShell 5.1，项目 `test-man`；
- 按上述步骤切换“自定义”并设置 `deleteToolApproval: true` 后，plan 下调用 `DeleteFile` 时 Trae 弹出“确认删除以下文件？跳过 Esc / 删除”对话框；
- 选择“删除”后文件移入回收站，agent 侧无 hook 审计记录（符合预期，拦截在 Trae 权限层而非 hook 层）；
- 对应 `global.json` 状态：`activeProfileId = defaultCustomProfile`、`filesystem.default = read_only`、`mcpToolApproval = false`。

## 后续（P1）实测结果（2026-12-15）

- `ToolSearch` 显示当前环境有 20 个延迟工具，包含 MCP 插件、`Exec`、`WebFetch`、`WebSearch`、`computer_*`、`browser_*` 等；
- plan 下 `DeferExecuteTool -> WebFetch` 成功，无 hook 拒绝、无审计记录，确认外层 `DeferExecuteTool` 不被 PreToolUse 覆盖；
- `DeferExecuteTool -> Exec` 内调用 `tools.Write` 返回 `tools.Write is not a function`，Exec 内部工具清单不含 `Write`/Shell 文件写入类工具，文件未创建；
- 当前结论：无本地文件写绕过；但 `DeferExecuteTool` 可调用有外部副作用的 MCP/桌面/浏览器工具。若接入此类能力，建议开启 `mcpToolApproval: true` 或用 `mcpRules` 限制；`Exec` 等内置延迟工具无法由 hook 拦截，属于宿主覆盖边界。
