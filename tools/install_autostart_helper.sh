#!/bin/bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE="$PROJECT_DIR/tools/assistant_autostart_helper.swift"
APP="/Applications/AssistantAutostartHelper.app"
LABEL="cn.rubintry.assistant.autostart"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG_DIR="$HOME/.openclaw/logs"
WORKSPACE_LINK="$HOME/.openclaw/workspace/voice-assistant/assistant-x-openclaw"
TMP_BIN="$(mktemp -t AssistantAutostartHelper)"
trap 'rm -f "$TMP_BIN"' EXIT

mkdir -p "$LOG_DIR" "$(dirname "$PLIST")" "$(dirname "$WORKSPACE_LINK")"
if [[ ! -e "$WORKSPACE_LINK" ]]; then
  ln -s "$PROJECT_DIR" "$WORKSPACE_LINK"
fi

swiftc "$SOURCE" -o "$TMP_BIN" \
  -framework AppKit -framework AVFoundation

mkdir -p "$APP/Contents/MacOS"
install -m 755 "$TMP_BIN" "$APP/Contents/MacOS/AssistantAutostartHelper"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleDisplayName</key><string>Assistant Autostart Helper</string>
  <key>CFBundleExecutable</key><string>AssistantAutostartHelper</string>
  <key>CFBundleIdentifier</key><string>cn.rubintry.assistant.autostart.helper</string>
  <key>CFBundleName</key><string>Assistant Autostart Helper</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.1</string>
  <key>CFBundleVersion</key><string>2</string>
  <key>LSUIElement</key><true/>
  <key>NSCameraUsageDescription</key><string>用于语音助手按需拍摄画面并回答视觉问题。</string>
  <key>NSMicrophoneUsageDescription</key><string>用于语音唤醒和语音指令识别。</string>
</dict></plist>
PLIST
codesign --force --deep --sign - "$APP"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$APP/Contents/MacOS/AssistantAutostartHelper</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$LOG_DIR/assistant-autostart-launchd.out</string>
  <key>StandardErrorPath</key><string>$LOG_DIR/assistant-autostart-launchd.err</string>
</dict></plist>
PLIST
plutil -lint "$PLIST" >/dev/null

launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
pkill -f '^/Applications/AssistantAutostartHelper.app/Contents/MacOS/AssistantAutostartHelper$' 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart -k "gui/$(id -u)/$LABEL"

echo "Assistant Autostart Helper 已安装并启动。"
echo "状态日志：$LOG_DIR/assistant-autostart.log"
