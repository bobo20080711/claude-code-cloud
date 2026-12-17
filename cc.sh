#!/usr/bin/env bash
# ====================================================================
# cc.sh — Claude Code 的 tmux 保活启动器
# SSH 断线后 claude 会话不丢，手机重连一条命令接回。
#
# 用法:
#   cc.sh [项目目录] [会话名]   新建或接回会话（默认会话名 cc）
#   cc.sh --list                列出所有保活会话
#   cc.sh --kill [会话名]       关闭指定会话（默认 cc）
#   cc.sh --help                帮助
# ====================================================================
set -euo pipefail

BRIDGE_PORT="${BRIDGE_PORT:-8082}"
BRIDGE_DIR="${HOME}/.a2o-bridge"
DEF_SESSION="cc"

need_cmd() { command -v "$1" >/dev/null 2>&1; }

# -------- 子命令：帮助 / 列表 / 关闭 --------
case "${1:-}" in
  --help|-h)
    sed -n '2,12p' "$0"
    exit 0
    ;;
  --list|-l)
    echo "当前保活会话："
    tmux list-sessions 2>/dev/null || echo "（无）"
    exit 0
    ;;
  --kill)
    SESSION="${2:-$DEF_SESSION}"
    if tmux has-session -t "$SESSION" 2>/dev/null; then
      tmux kill-session -t "$SESSION"
      echo "已关闭会话: $SESSION"
    else
      echo "会话不存在: $SESSION"
    fi
    exit 0
    ;;
esac

# -------- 确保 tmux --------
if ! need_cmd tmux; then
  echo "[*] 未找到 tmux，正在安装..."
  sudo apt-get update -y >/dev/null 2>&1
  sudo apt-get install -y tmux >/dev/null 2>&1
  need_cmd tmux || { echo "[!] tmux 安装失败"; exit 1; }
fi

# -------- 检查桥接器，必要时拉起 --------
if ! curl -fsS "http://127.0.0.1:${BRIDGE_PORT}/v1/models" >/dev/null 2>&1; then
  echo "[*] 桥接器未响应，尝试重启 a2o-bridge..."
  systemctl --user restart a2o-bridge.service 2>/dev/null || true
  sleep 2
  curl -fsS "http://127.0.0.1:${BRIDGE_PORT}/v1/models" >/dev/null 2>&1 \
    || echo "[!] 桥接器仍未响应，检查: journalctl --user -u a2o-bridge -f"
fi

# -------- 项目目录与会话名 --------
PROJ="${1:-$PWD}"
SESSION="${2:-$DEF_SESSION}"
if [ "$SESSION" = "$DEF_SESSION" ] && [ "$PROJ" != "$PWD" ]; then
  SAFE="$(basename "$PROJ" | tr -cd '[:alnum:]_-' | cut -c1-24)"
  [ -n "$SAFE" ] && SESSION="cc-${SAFE}"
fi
[ -d "$PROJ" ] || { echo "[!] 目录不存在: $PROJ"; exit 1; }

# -------- 会话内启动脚本（环境变量在会话内生效，重连不丢） --------
mkdir -p "$BRIDGE_DIR"
LAUNCH="${BRIDGE_DIR}/.session-launch.sh"
cat > "$LAUNCH" <<EOI
#!/usr/bin/env bash
export ANTHROPIC_BASE_URL="http://127.0.0.1:${BRIDGE_PORT}"
export ANTHROPIC_API_KEY="unused"
export ANTHROPIC_MODEL="claude-3-5-sonnet-20241022"
export ANTHROPIC_SMALL_FAST_MODEL="claude-3-5-haiku-20241022"
cd "$PROJ"
echo "=== Claude Code 会话 | 项目: $PROJ | 断线后重连: cc.sh $PROJ $SESSION ==="
exec claude
EOI
chmod +x "$LAUNCH"

# -------- 新建或接回 --------
if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "[*] 接回已有会话: $SESSION （项目: $PROJ）"
  tmux attach-session -t "$SESSION"
else
  echo "[*] 新建保活会话: $SESSION （项目: $PROJ）"
  tmux new-session -d -s "$SESSION" -x 200 -y 50 "$LAUNCH"
  tmux set-option -t "$SESSION" remain-on-exit on 2>/dev/null || true
  echo "[*] 已启动。正在接入..."
  tmux attach-session -t "$SESSION"
fi
