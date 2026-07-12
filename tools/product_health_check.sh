#!/bin/bash
set -uo pipefail

OPENCLAW="${OPENCLAW:-$HOME/.local/bin/openclaw}"
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
STOP_SENTINEL="$PROJECT_DIR/.assistant_stopped"
QWEN3_DIR="$PROJECT_DIR/models/sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25"
FAILED=0
pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; FAILED=1; }

for port in 18789 18790 17889; do
  if lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then pass "TCP $port 正在监听"; else fail "TCP $port 未监听"; fi
done

if [[ -e "$STOP_SENTINEL" ]]; then
  fail '检测到主动停止标记（当前不是运行态）'
else
  pass '未检测到主动停止标记'
fi

helper_count="$(pgrep -f '^/Applications/AssistantAutostartHelper.app/Contents/MacOS/AssistantAutostartHelper$' 2>/dev/null | wc -l | tr -d ' ')"
if [[ "$helper_count" == "1" ]]; then pass 'Helper 单实例运行'; else fail "Helper 实例数异常 ($helper_count)"; fi

if pgrep -f '^/Applications/control_center.app/Contents/MacOS/control_center$' >/dev/null 2>&1; then
  pass 'Control Center 正在运行'
else
  fail 'Control Center 未运行'
fi

for model_file in conv_frontend.onnx encoder.int8.onnx decoder.int8.onnx tokenizer/vocab.json; do
  if [[ -e "$QWEN3_DIR/$model_file" ]]; then pass "Qwen3-ASR $model_file"; else fail "缺少 Qwen3-ASR $model_file"; fi
done

if launchctl print "gui/$(id -u)/cn.rubintry.assistant.autostart" 2>/dev/null | grep -q 'state = running'; then
  pass '自动恢复 LaunchAgent 正在运行'
else
  fail '自动恢复 LaunchAgent 未运行'
fi

if [[ -x "$OPENCLAW" ]] && "$OPENCLAW" health >/dev/null 2>&1; then
  pass 'OpenClaw Gateway 健康检查'
else
  fail 'OpenClaw Gateway 健康检查'
fi

if [[ -x "$OPENCLAW" ]]; then
  agents="$($OPENCLAW agents list 2>/dev/null || true)"
  for agent in main jarvis lin-meimei; do
    if grep -A4 -- "- $agent" <<<"$agents" | grep -q 'deepseek/deepseek-chat'; then
      pass "$agent 使用 DeepSeek Chat"
    else
      fail "$agent 模型配置"
    fi
  done
  devices="$($OPENCLAW devices list 2>/dev/null || true)"
  if grep -q '^Pending' <<<"$devices"; then fail '存在待审批设备'; else pass '无待审批设备'; fi
fi

if curl -fsS -X POST http://127.0.0.1:18790/dnd >/dev/null \
  && curl -fsS -X POST http://127.0.0.1:18790/dnd/disable >/dev/null; then
  pass '勿扰模式 API'
else
  fail '勿扰模式 API'
fi

image="$(mktemp -t jarvis-health-camera).jpg"
if curl -fsS --max-time 20 http://127.0.0.1:18790/camera/snapshot -o "$image" \
  && file "$image" | grep -q 'JPEG image data'; then
  pass "摄像头快照 ($(stat -f%z "$image") bytes)"
else
  fail '摄像头快照'
fi
rm -f "$image"

latest_log="$(ls -t "$PROJECT_DIR"/logs/jarvis_*.log 2>/dev/null | head -1 || true)"
if [[ -n "$latest_log" ]] && grep -q 'Qwen3-ASR.*离线识别器创建成功' "$latest_log"; then
  pass '最新日志确认 Qwen3-ASR 已启用'
else
  fail '最新日志未确认 Qwen3-ASR 已启用'
fi
if [[ -n "$latest_log" ]] && grep -q '开始监听' "$latest_log"; then
  pass '最新日志确认助手已进入监听'
else
  fail '最新日志未确认助手进入监听'
fi

if [[ "${1:-}" == "--live-model" && -x "$OPENCLAW" ]]; then
  nonce="$(date +%s)"
  tmp="$(mktemp -d -t jarvis-model-check)"
  for agent in main jarvis lin-meimei; do
    "$OPENCLAW" agent --agent "$agent" --session-id "health-$nonce-$agent" \
      --message "只回复：OK-$agent-$nonce" --json --timeout 90 >"$tmp/$agent.json" 2>/dev/null &
  done
  wait
  for agent in main jarvis lin-meimei; do
    if grep -q "OK-$agent-$nonce" "$tmp/$agent.json"; then pass "$agent 真实模型调用"; else fail "$agent 真实模型调用"; fi
  done
  rm -rf "$tmp"
fi

exit "$FAILED"
