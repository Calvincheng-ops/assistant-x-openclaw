#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="/Applications/control_center.app"
BACKUP_DIR="$HOME/.openclaw/backups/assistant-x-openclaw"
STAMP="$(date +%Y%m%d_%H%M%S)"
BUILD="$(mktemp -d -t native-control-center)"
trap 'rm -rf "$BUILD"' EXIT

swiftc "$ROOT/tools/native_control_center.swift" \
  -o "$BUILD/control_center" \
  -framework AppKit \
  -framework Foundation

mkdir -p "$BUILD/control_center.app/Contents/MacOS" "$BUILD/control_center.app/Contents/Resources"
cp "$BUILD/control_center" "$BUILD/control_center.app/Contents/MacOS/control_center"
if [[ -f "$APP/Contents/Resources/AppIcon.icns" ]]; then
  cp "$APP/Contents/Resources/AppIcon.icns" "$BUILD/control_center.app/Contents/Resources/AppIcon.icns"
fi
cat > "$BUILD/control_center.app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "https://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleDevelopmentRegion</key><string>zh_CN</string>
  <key>CFBundleExecutable</key><string>control_center</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleIdentifier</key><string>cn.rubintry.assistant.ctrl.center.controlCenter</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>语音助手控制中心</string>
  <key>CFBundleDisplayName</key><string>语音助手控制中心</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.1.0</string>
  <key>CFBundleVersion</key><string>2</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NSAppleEventsUsageDescription</key><string>声纹管理需要打开终端运行作者提供的录入脚本。</string>
  <key>NSMicrophoneUsageDescription</key><string>声纹录入和语音识别需要使用麦克风。</string>
  <key>NSCameraUsageDescription</key><string>语音助手视觉功能需要使用摄像头。</string>
  <key>NSPrincipalClass</key><string>NSApplication</string>
</dict></plist>
PLIST

codesign --force --deep --sign - "$BUILD/control_center.app"
mkdir -p "$BACKUP_DIR"
/usr/bin/osascript -e 'tell application id "cn.rubintry.assistant.ctrl.center.controlCenter" to quit' >/dev/null 2>&1 || true
pkill -f '/Applications/control_center.app/Contents/MacOS/control_center' >/dev/null 2>&1 || true
sleep 1
if [[ -d "$APP" ]]; then
  cp -R "$APP" "$BACKUP_DIR/control_center_$STAMP.app"
  rm -rf "$APP"
fi
cp -R "$BUILD/control_center.app" "$APP"
codesign --verify --deep --strict "$APP"
open "$APP"
echo "Installed native Control Center; backup: $BACKUP_DIR/control_center_$STAMP.app"
