# Claude Code CloudBox (GitHub Codespaces)

手机发任务 → Codespace 的 Claude Code 执行 → 结果回手机浏览器/SSH。
模型走手机 workbuddy 网关（经隧道）。

## 用前必读：隧道 URL 会过期
`setup-bridge.sh` 里的 `TUNNEL_URL` 是手机网关的公网隧道（pinggy 免费版 60 分钟过期）。
- 过期表现：Claude Code 报连不上模型
- 修复：手机 Minis 里重开隧道（有自动保活任务），拿到新 URL 后：
  1. 改 `setup-bridge.sh` 的 `TUNNEL_URL`
  2. Codespace 终端跑 `cc-restart-bridge`

## 使用
Codespace 建好、终端就绪后：
```bash
cc ~/workspaces/claude-code-cloud     # 启动（tmux 保活）
cc --list                             # 会话列表
cc-restart-bridge                     # 隧道换了就重启桥接
```

## 架构
```
Claude Code (Codespace, Anthropic协议)
  → 桥接器 :8082 (Anthropic→OpenAI)
  → 公网隧道 (pinggy)
  → 手机网关 :7864 (workbuddy)
```
