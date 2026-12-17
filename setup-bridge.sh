#!/usr/bin/env bash
# Codespace 容器创建后运行：装桥接器 + systemd 用户服务 + cc/tmux 保活命令
set -uo pipefail

TUNNEL_URL="https://gthxl-240e-40f-2100-ddf7--1.run.pinggy-free.link"
API_KEY="sk-a16762ac4e9de43773557871f9307fc9ba19e07d"
BIG_MODEL="cn:glm-5.4"
SMALL_MODEL="cn:deepseek-v4-flash"
BRIDGE_PORT="8082"
D="$HOME/.a2o-bridge"
mkdir -p "$D"

echo "[1/4] 写桥接器"
cp "$(dirname "$0")/anthropic2openai.py" "$D/anthropic2openai.py"
chmod +x "$D/anthropic2openai.py"

echo "[2/4] 写 cc.sh (tmux 保活)"
cp "$(dirname "$0")/cc.sh" "$D/cc.sh"
chmod +x "$D/cc.sh"

echo "[3/4] 桥接器服务(直接后台,不依赖systemd)"
cat > "$D/start-bridge.sh" <<EOF
#!/usr/bin/env bash
pkill -f "anthropic2openai.py" 2>/dev/null || true
sleep 1
export OPENAI_BASE_URL="${TUNNEL_URL}/v1"
export OPENAI_API_KEY="${API_KEY}"
export MODEL_BIG="${BIG_MODEL}"
export MODEL_SMALL="${SMALL_MODEL}"
nohup python3 "$D/anthropic2openai.py" --host 127.0.0.1 --port ${BRIDGE_PORT} > "$D/bridge.log" 2>&1 < /dev/null &
sleep 2
curl -fsS "http://127.0.0.1:${BRIDGE_PORT}/v1/models" >/dev/null 2>&1 && echo "bridge OK" || echo "bridge FAILED: see $D/bridge.log"
EOF
chmod +x "$D/start-bridge.sh"
bash "$D/start-bridge.sh"

echo "[4/4] 全局快捷命令 cc / cc-restart-bridge"
mkdir -p "$HOME/.local/bin"
ln -sf "$D/cc.sh" "$HOME/.local/bin/cc"
ln -sf "$D/start-bridge.sh" "$HOME/.local/bin/cc-restart-bridge"
grep -q '\.local/bin' "$HOME/.bashrc" 2>/dev/null || echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
export PATH="$HOME/.local/bin:$PATH"

echo "==== READY ===="
echo "开始: cc ~/项目   断线接回: cc ~/项目   重启桥接: cc-restart-bridge"
echo "注意: 隧道URL60分钟过期, 过期后运行 cc-restart-bridge 前先从手机取新URL更新本脚本的 TUNNEL_URL"
