import AppKit
import Foundation

private let helperLabel = "cn.rubintry.assistant.autostart"
private let apiPort = 18790
private let overlayPort = 17889

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private var window: NSWindow!
    private var statusLabel: NSTextField!
    private var statusDot: NSView!
    private var startButton: NSButton!
    private var stopButton: NSButton!
    private var logView: NSTextView!
    private var timer: Timer?
    private var statusItem: NSStatusItem!
    private var lastLogPath: String?
    private var lastLogSize: UInt64 = 0

    private var projectDir: String {
        NSHomeDirectory() + "/.openclaw/workspace/voice-assistant/assistant-x-openclaw"
    }

    private var stopSentinel: String { projectDir + "/.assistant_stopped" }

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildWindow()
        buildStatusItem()
        DistributedNotificationCenter.default().addObserver(
            self,
            selector: #selector(handleStartNotification(_:)),
            name: Notification.Name("cn.rubintry.assistant.control.start"),
            object: nil
        )
        DistributedNotificationCenter.default().addObserver(
            self,
            selector: #selector(handleStopNotification(_:)),
            name: Notification.Name("cn.rubintry.assistant.control.stop"),
            object: nil
        )
        refreshAll()
        timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            self?.refreshAll()
        }
        RunLoop.main.add(timer!, forMode: .common)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
        DistributedNotificationCenter.default().removeObserver(self)
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        window.orderOut(nil)
        return false
    }

    func applicationShouldHandleReopen(
        _ sender: NSApplication,
        hasVisibleWindows flag: Bool
    ) -> Bool {
        if !flag {
            window.makeKeyAndOrderFront(nil)
            sender.activate(ignoringOtherApps: true)
        }
        return true
    }

    private func buildWindow() {
        window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 900, height: 620),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "语音助手控制中心"
        window.center()
        window.minSize = NSSize(width: 720, height: 480)
        window.delegate = self

        let root = NSView()
        root.translatesAutoresizingMaskIntoConstraints = false
        window.contentView = root

        let title = NSTextField(labelWithString: "语音助手控制中心")
        title.font = .systemFont(ofSize: 28, weight: .bold)
        title.alignment = .center
        title.translatesAutoresizingMaskIntoConstraints = false

        statusDot = NSView()
        statusDot.wantsLayer = true
        statusDot.layer?.cornerRadius = 5
        statusDot.translatesAutoresizingMaskIntoConstraints = false

        statusLabel = NSTextField(labelWithString: "正在检测…")
        statusLabel.font = .systemFont(ofSize: 14, weight: .medium)
        statusLabel.translatesAutoresizingMaskIntoConstraints = false

        let statusRow = NSStackView(views: [statusDot, statusLabel])
        statusRow.orientation = .horizontal
        statusRow.alignment = .centerY
        statusRow.spacing = 8
        statusRow.translatesAutoresizingMaskIntoConstraints = false

        startButton = makeButton("启动", color: .systemGreen, action: #selector(startAssistant))
        stopButton = makeButton("停止", color: .systemRed, action: #selector(stopAssistant))
        let clearButton = makeButton("清空控制台", color: .controlAccentColor, action: #selector(clearConsole))
        let speakerButton = makeButton("声纹管理", color: .controlAccentColor, action: #selector(openSpeakerManager))
        let logsButton = makeButton("打开日志", color: .controlAccentColor, action: #selector(openLogs))

        let buttons = NSStackView(views: [startButton, stopButton, clearButton, speakerButton, logsButton])
        buttons.orientation = .horizontal
        buttons.alignment = .centerY
        buttons.spacing = 12
        buttons.distribution = .fillEqually
        buttons.translatesAutoresizingMaskIntoConstraints = false

        logView = NSTextView()
        logView.isEditable = false
        logView.isSelectable = true
        logView.font = NSFont.monospacedSystemFont(ofSize: 12, weight: .regular)
        logView.textColor = NSColor(calibratedWhite: 0.88, alpha: 1)
        logView.backgroundColor = NSColor(calibratedWhite: 0.09, alpha: 1)
        logView.textContainerInset = NSSize(width: 12, height: 12)
        logView.autoresizingMask = [.width]

        let scroll = NSScrollView()
        scroll.borderType = .noBorder
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.documentView = logView
        scroll.wantsLayer = true
        scroll.layer?.cornerRadius = 8
        scroll.translatesAutoresizingMaskIntoConstraints = false

        let consoleTitle = NSTextField(labelWithString: "控制台输出（最新运行日志）")
        consoleTitle.font = .systemFont(ofSize: 12, weight: .medium)
        consoleTitle.textColor = .secondaryLabelColor
        consoleTitle.translatesAutoresizingMaskIntoConstraints = false

        for view in [title, statusRow, buttons, consoleTitle, scroll] { root.addSubview(view) }

        NSLayoutConstraint.activate([
            title.topAnchor.constraint(equalTo: root.topAnchor, constant: 26),
            title.centerXAnchor.constraint(equalTo: root.centerXAnchor),
            statusRow.topAnchor.constraint(equalTo: title.bottomAnchor, constant: 10),
            statusRow.centerXAnchor.constraint(equalTo: root.centerXAnchor),
            statusDot.widthAnchor.constraint(equalToConstant: 10),
            statusDot.heightAnchor.constraint(equalToConstant: 10),
            buttons.topAnchor.constraint(equalTo: statusRow.bottomAnchor, constant: 22),
            buttons.centerXAnchor.constraint(equalTo: root.centerXAnchor),
            buttons.leadingAnchor.constraint(greaterThanOrEqualTo: root.leadingAnchor, constant: 28),
            buttons.trailingAnchor.constraint(lessThanOrEqualTo: root.trailingAnchor, constant: -28),
            consoleTitle.topAnchor.constraint(equalTo: buttons.bottomAnchor, constant: 24),
            consoleTitle.leadingAnchor.constraint(equalTo: root.leadingAnchor, constant: 28),
            scroll.topAnchor.constraint(equalTo: consoleTitle.bottomAnchor, constant: 8),
            scroll.leadingAnchor.constraint(equalTo: root.leadingAnchor, constant: 24),
            scroll.trailingAnchor.constraint(equalTo: root.trailingAnchor, constant: -24),
            scroll.bottomAnchor.constraint(equalTo: root.bottomAnchor, constant: -24)
        ])
    }

    private func makeButton(_ title: String, color: NSColor, action: Selector) -> NSButton {
        let button = NSButton(title: title, target: self, action: action)
        button.bezelStyle = .rounded
        button.controlSize = .large
        button.contentTintColor = color
        button.translatesAutoresizingMaskIntoConstraints = false
        button.widthAnchor.constraint(greaterThanOrEqualToConstant: 112).isActive = true
        return button
    }

    private func buildStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem.button {
            button.image = NSImage(systemSymbolName: "waveform.circle.fill", accessibilityDescription: "语音助手")
            button.toolTip = "语音助手控制中心"
        }
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "显示控制中心", action: #selector(showWindow), keyEquivalent: ""))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "启动语音助手", action: #selector(startAssistant), keyEquivalent: ""))
        menu.addItem(NSMenuItem(title: "停止语音助手", action: #selector(stopAssistant), keyEquivalent: ""))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "退出控制中心", action: #selector(quitApp), keyEquivalent: "q"))
        for item in menu.items { item.target = self }
        statusItem.menu = menu
    }

    @objc private func handleStartNotification(_ notification: Notification) {
        startAssistant()
    }

    @objc private func handleStopNotification(_ notification: Notification) {
        stopAssistant()
    }

    @objc private func showWindow() {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc private func quitApp() { NSApp.terminate(nil) }

    @objc private func startAssistant() {
        do {
            if FileManager.default.fileExists(atPath: stopSentinel) {
                try FileManager.default.removeItem(atPath: stopSentinel)
            }
            appendLocalLog("[控制中心] 已请求启动，正在等待自动守护恢复服务…")
            run("/bin/launchctl", ["kickstart", "-k", "gui/\(getuid())/\(helperLabel)"])
        } catch {
            appendLocalLog("[控制中心] 启动失败：\(error.localizedDescription)")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.refreshAll() }
    }

    @objc private func stopAssistant() {
        do {
            try "stopped by control center\n".write(toFile: stopSentinel, atomically: true, encoding: .utf8)
            appendLocalLog("[控制中心] 已请求停止，自动守护不会重新拉起服务。")
            terminateListeners(on: apiPort)
            terminateListeners(on: overlayPort)
        } catch {
            appendLocalLog("[控制中心] 停止失败：\(error.localizedDescription)")
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.refreshAll() }
    }

    @objc private func clearConsole() {
        logView.string = ""
        lastLogPath = nil
        lastLogSize = 0
    }

    @objc private func openLogs() {
        NSWorkspace.shared.open(URL(fileURLWithPath: projectDir + "/logs", isDirectory: true))
    }

    @objc private func openSpeakerManager() {
        let script = """
        tell application "Terminal"
          activate
          do script "cd '\(projectDir.replacingOccurrences(of: "'", with: "'\\''"))' && curl -fsS -X POST http://127.0.0.1:18790/dnd >/dev/null 2>&1; trap 'curl -fsS -X POST http://127.0.0.1:18790/dnd/disable >/dev/null 2>&1' EXIT; ./venv/bin/python scripts/enroll_speaker.py"
        end tell
        """
        var error: NSDictionary?
        if NSAppleScript(source: script)?.executeAndReturnError(&error) == nil, let error {
            appendLocalLog("[控制中心] 无法打开声纹管理：\(error)")
        } else {
            appendLocalLog("[控制中心] 已在终端打开声纹管理。")
        }
    }

    private func terminateListeners(on port: Int) {
        let output = capture("/usr/sbin/lsof", ["-tiTCP:\(port)", "-sTCP:LISTEN"])
        for line in output.split(separator: "\n") {
            if let pid = Int32(line.trimmingCharacters(in: .whitespacesAndNewlines)) {
                kill(pid, SIGTERM)
            }
        }
    }

    private func refreshAll() {
        let running = isListening(port: apiPort)
        let intentionallyStopped = FileManager.default.fileExists(atPath: stopSentinel)
        statusLabel.stringValue = running ? "运行中 · DeepSeek · Qwen3-ASR" : (intentionallyStopped ? "已停止" : "正在自动恢复…")
        statusDot.layer?.backgroundColor = (running ? NSColor.systemGreen : intentionallyStopped ? NSColor.systemGray : NSColor.systemOrange).cgColor
        startButton.isEnabled = !running
        stopButton.isEnabled = running || !intentionallyStopped
        statusItem.button?.contentTintColor = running ? .systemGreen : intentionallyStopped ? .secondaryLabelColor : .systemOrange
        refreshLogs()
    }

    private func isListening(port: Int) -> Bool {
        !capture("/usr/sbin/lsof", ["-tiTCP:\(port)", "-sTCP:LISTEN"]).trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    private func refreshLogs() {
        guard let files = try? FileManager.default.contentsOfDirectory(atPath: projectDir + "/logs") else { return }
        let candidates = files.filter { $0.hasPrefix("jarvis_") && $0.hasSuffix(".log") }
        let sorted = candidates.sorted { a, b in
            let pa = projectDir + "/logs/" + a
            let pb = projectDir + "/logs/" + b
            let da = (try? FileManager.default.attributesOfItem(atPath: pa)[.modificationDate] as? Date) ?? .distantPast
            let db = (try? FileManager.default.attributesOfItem(atPath: pb)[.modificationDate] as? Date) ?? .distantPast
            return da > db
        }
        guard let newest = sorted.first else { return }
        let path = projectDir + "/logs/" + newest
        let attrs = try? FileManager.default.attributesOfItem(atPath: path)
        let size = (attrs?[.size] as? NSNumber)?.uint64Value ?? 0
        guard path != lastLogPath || size != lastLogSize else { return }
        lastLogPath = path
        lastLogSize = size
        guard let data = FileManager.default.contents(atPath: path), let text = String(data: data, encoding: .utf8) else { return }
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false)
        logView.string = lines.suffix(500).joined(separator: "\n")
        logView.scrollToEndOfDocument(nil)
    }

    private func appendLocalLog(_ message: String) {
        let prefix = logView.string.isEmpty ? "" : "\n"
        logView.string += prefix + message
        logView.scrollToEndOfDocument(nil)
    }

    @discardableResult
    private func run(_ executable: String, _ arguments: [String]) -> Int32 {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        do {
            try process.run()
            process.waitUntilExit()
            return process.terminationStatus
        } catch {
            return -1
        }
    }

    private func capture(_ executable: String, _ arguments: [String]) -> String {
        let process = Process()
        let pipe = Pipe()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        process.standardOutput = pipe
        process.standardError = Pipe()
        do {
            try process.run()
            process.waitUntilExit()
            return String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        } catch {
            return ""
        }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
