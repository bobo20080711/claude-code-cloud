# 云机 Claude Code 的 REA 配置（已完成）

## 状态（2026-12-17 实测）
- REA 版本：rea-agents 7.1.0
- Node：24.24.0（REA 需要 22+，已用 nvm 装在系统级目录）
- MCP 注册：`~/.claude.json` 的 `mcpServers.rea`，用 Node24 绝对路径 + rea mcp
- Skill：`~/.claude/skills/reverse-engineer-anything/`
- 工具加载：Claude Code 里 **285 个** `mcp__rea__*` 工具全部可用（实测列出）
- 健康检查：`rea doctor --client claude_code` → healthy: True
- CLI 实测：`analyze-javascript-application` 跑通
- 备份：注册前 `~/.claude.json.rea.backup`

## 可用的分析能力（内置，无需额外引擎）
- JavaScript / Electron / ASAR 分析
- ZIP / APK / IPA / DMG / PyInstaller 清单
- HAR / SAZ / qlog 网络抓包分析
- PDF、.NET 托管程序集、固件基础分析
- 浏览器场景录制、程序对比、版本对比

## Native 反编译引擎（已安装并验证，2026-12-17）
- **JDK**：Temurin 25.0.5.1 LTS（`~/tools/jdk-25.0.5.1+2`，SHA256 校验通过）
- **Ghidra 12.2**：`~/tools/ghidra_12.2_PUBLIC`（SHA256 `2c2cd776...` 校验通过）
  - 实测：`decompile-all calc --name add` 成功反编译出 `return param_2 + param_1 + 0x2a;`（0x2a=42），引擎真实工作
  - 产物：`~/rea-test/decomp2/functions/0x101149.c`
- **JADX MCP 0.8.0**：`~/tools/jadx/jadx-mcp.jar`（SHA256 `4b9a01c2...` 校验通过）
  - 实测：jar 可直接启动（stdio/http MCP），`rea doctor --provider jadx` → healthy
- **Kuna 1.1022**：`~/tools/kuna/kuna-v1.1022-linux-x86_64/kuna`（REA 要求 ≥1.1000，满足）
  - 实测：`kuna decompile ./calc add` → `return a1 + a0 + 0x2a;`（正确）
- **Hopper（官方免费 demo）**：`/opt/hopper/bin/Hopper`（REA `setup --install-hopper` 自动装，PGP 签名校验 + Xvfb 私有显示）
  - `rea doctor`：hopper / hopper-version / hopper-demo-runtime 全 OK
  - 手动装了 Xvfb 依赖 + `pkexec→sudo` 兼容层（Codespace 无 pkexec）
- 环境变量已注入 `.claude.json` 的 `mcpServers.rea.env`（6 项：JAVA_HOME/PATH/GHIDRA_INSTALL_DIR/REA_JADX_MCP_JAR/REA_KUNA_COMMAND/HOPPER_LAUNCHER_PATH）
- 配置备份：`~/.claude.json.rea-engines-backup`、`~/.claude.json.rea.backup`
- 未装：**IDA**（商业授权；用户提供的 `IDA9.5一键部署.exe` 是 Windows Bandizip SFX 自解压包（718MB），内部为 Windows 版 IDA，无法在 Linux 云机运行）

## 注意
- 改 MCP 环境变量后需重启 Claude Code 才在新会话生效；但 `claude -p` 每次是新进程，已直接读到新 env
- Ghidra 首次分析会自动建库，稍慢属正常
- 想让 Ghidra 保留分析标注：设 `REA_GHIDRA_CHECKPOINT_DIR` 到私有目录（需重启 MCP）

## 怎么用
在方式 A 里直接给我目标，例如：
- "用 REA 分析这个 APK 的权限和入口"（需 JADX 才能深挖代码）
- "用 REA 分析这个 JS 文件/ASAR 的功能"（内置的，直接能跑）
- "用 REA 看这个 zip 里有什么"（内置）

我会通过 SSH 在云机调用 Claude Code，它会自动用已加载的 REA 工具。

## 云机上的手动命令
```bash
rea doctor                    # 健康检查（新 shell 里 alias 生效）
rea analyze-javascript-application /绝对路径 --json
```
REA MCP 由 Claude Code 自动加载，无需手动启动。
