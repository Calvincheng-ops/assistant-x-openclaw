# 本机完整部署说明（macOS）

本机部署采用 **OpenClaw + DeepSeek API + Python 3.11**，不依赖 Harness Agent。

## 已安装组件

- OpenClaw Gateway：登录后由 `ai.openclaw.gateway` LaunchAgent 启动。
- 语音助手：`scripts/start.sh` 使用项目的 Python 3.11 虚拟环境启动。
- Control Center：`/Applications/control_center.app`。
- HUD Overlay：`/Applications/assistant_overlay.app`。
- 自动恢复 Helper：`/Applications/AssistantAutostartHelper.app`，由
  `cn.rubintry.assistant.autostart` LaunchAgent 管理。

Helper 会监控 Gateway、Control Center、Python API 和 Overlay；意外退出后会自动恢复。
控制中心每两秒探测 Python API，因此即使服务由 Helper 拉起，界面运行状态也会自动同步，
不再需要 macOS 辅助功能权限。用户在控制中心主动停止时会写入本地停止标记，Helper
不会错误地把服务再次拉起；再次点击启动会清除标记并恢复自动守护。

## 使用

1. 登录 macOS 后等待数秒，三项服务会自动启动。
2. 说“贾维斯”（或配置的变体）进入连续对话。
3. 说“退下”退出连续对话并返回唤醒词待机。
4. 说“林妹妹何在”切换至林妹妹角色。

当前没有有效声纹样本，因此 `.env` 中设置了
`SPEAKER_VERIFICATION_ENABLED=false`。完成有效声纹录入后可改为 `true` 并重启。

## 健康检查

```bash
./tools/product_health_check.sh
```

包含真实 DeepSeek 调用的检查（会产生少量 API 用量）：

```bash
./tools/product_health_check.sh --live-model
```

## 日志

- 助手完整运行日志：`logs/jarvis_*.log`
- 自动恢复日志：`~/.openclaw/logs/assistant-autostart.log`
- Helper 拉起服务的控制台日志：`~/.openclaw/logs/assistant-service-launchd.log`
- OpenClaw Gateway 日志：`~/.openclaw/logs/gateway.log`

日志和配置中可能包含用户对话内容，不要公开上传。API Key、Gateway Token、设备私钥
均不应写入文档或提交到 Git；项目 `.env` 已被 `.gitignore` 忽略。

## 重新安装自动恢复 Helper

```bash
./tools/install_autostart_helper.sh
```

首次运行会请求麦克风、摄像头权限。控制中心状态通过本地端口探测同步，不需要辅助功能权限。
Helper 不需要 Harness Agent。

## 主动停止与自动恢复

控制中心点击“停止”时会创建：

```text
.assistant_stopped
```

Helper 检测到该标记后不会自动拉起 Python API 或 Overlay，并会确保相关服务停止。点击“启动”会删除该标记，再次启动服务并恢复自动守护。最终正常运行状态下不应存在该文件。

控制中心每 2 秒连接 `127.0.0.1:18790` 获取真实运行状态。因此 Python 服务由 Helper 恢复后，界面也会自动更新为“运行中”，不依赖控制中心自己持有的子进程对象。

## Qwen3-ASR 离线模型

模型已安装到：

```text
models/sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25
```

启动日志中应出现：

```text
[Qwen3-ASR] 离线识别器创建成功
[配置] 使用 Qwen3-ASR 离线识别模式
```

若模型缺失或初始化失败，程序会自动回退到流式识别；健康检查会把这种状态报告为失败。

## 重建 macOS Control Center

Flutter SDK 安装在：

```text
~/.local/share/flutter
```

需要完整 Xcode（仅安装 Command Line Tools 不足）和 CocoaPods。环境准备好后执行：

```bash
cd control_center
~/.local/share/flutter/bin/flutter pub get
~/.local/share/flutter/bin/cache/dart-sdk/bin/dart analyze
~/.local/share/flutter/bin/flutter build macos --release
```

构建产物位于：

```text
control_center/build/macos/Build/Products/Release/control_center.app
```

覆盖 `/Applications/control_center.app` 前应先退出旧应用并备份。安装后可执行 ad-hoc 签名：

```bash
codesign --force --deep --sign - /Applications/control_center.app
```

## 当前安装的 Control Center

由于本机没有完整 Xcode，当前已使用 `swiftc` 构建并安装原生 macOS 控制中心，避免产品依赖尚未安装的开发环境。它保留了日常使用需要的功能：

- 每 2 秒同步真实运行状态；
- 启动、停止以及主动停止标记；
- 菜单栏常驻入口；
- 最新运行日志查看与日志目录入口；
- 声纹管理入口；
- 被意外关闭后由 Helper 自动恢复。

原作者的 Flutter 源码和状态同步改动仍保留在 `control_center/`，以后安装完整 Xcode 后可以重新构建 Flutter 版本。当前原生版本可用以下命令重建安装：

```bash
./tools/install_native_control_center.sh
```

安装脚本会先备份已有应用到：

```text
~/.openclaw/backups/assistant-x-openclaw/
```
