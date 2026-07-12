import AppKit
import AVFoundation
import Foundation

let home = FileManager.default.homeDirectoryForCurrentUser.path
let projectDirectory = home + "/.openclaw/workspace/voice-assistant/assistant-x-openclaw"
let logDirectory = home + "/.openclaw/logs"
let logPath = logDirectory + "/assistant-autostart.log"
let serviceLogPath = logDirectory + "/assistant-service-launchd.log"
let stopSentinelPath = projectDirectory + "/.assistant_stopped"
let bundleIdentifier = "cn.rubintry.assistant.autostart.helper"
let currentPID = ProcessInfo.processInfo.processIdentifier

try? FileManager.default.createDirectory(atPath: logDirectory, withIntermediateDirectories: true)

// A manually opened copy must not compete with the LaunchAgent-managed copy.
let siblingPIDs = NSRunningApplication.runningApplications(withBundleIdentifier: bundleIdentifier)
    .map(\.processIdentifier)
    .filter { $0 != currentPID }
if siblingPIDs.contains(where: { $0 < currentPID }) {
    exit(0)
}

func rotateLogIfNeeded(_ path: String, maxBytes: UInt64 = 2 * 1024 * 1024) {
    guard let attrs = try? FileManager.default.attributesOfItem(atPath: path),
          let size = attrs[.size] as? UInt64,
          size > maxBytes else { return }
    let backup = path + ".1"
    try? FileManager.default.removeItem(atPath: backup)
    try? FileManager.default.moveItem(atPath: path, toPath: backup)
}

rotateLogIfNeeded(logPath)
rotateLogIfNeeded(serviceLogPath, maxBytes: 8 * 1024 * 1024)

func log(_ message: String) {
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd HH:mm:ss"
    let line = "[\(formatter.string(from: Date()))] \(message)\n"
    guard let data = line.data(using: .utf8) else { return }
    if !FileManager.default.fileExists(atPath: logPath) {
        FileManager.default.createFile(atPath: logPath, contents: data)
        return
    }
    if let handle = try? FileHandle(forWritingTo: URL(fileURLWithPath: logPath)) {
        defer { try? handle.close() }
        _ = try? handle.seekToEnd()
        try? handle.write(contentsOf: data)
    }
}

@discardableResult
func run(_ executable: String, _ arguments: [String]) -> (Int32, String) {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: executable)
    process.arguments = arguments
    let output = Pipe()
    process.standardOutput = output
    process.standardError = Pipe()
    do {
        try process.run()
        process.waitUntilExit()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        return (process.terminationStatus, String(data: data, encoding: .utf8) ?? "")
    } catch {
        return (-1, "")
    }
}

func processId(named name: String) -> pid_t? {
    let result = run("/usr/bin/pgrep", ["-x", name])
    guard result.0 == 0,
          let first = result.1.split(separator: "\n").first,
          let pid = Int32(first.trimmingCharacters(in: .whitespacesAndNewlines)) else {
        return nil
    }
    return pid
}

func portReady(_ port: Int) -> Bool {
    run("/usr/sbin/lsof", ["-nP", "-iTCP:\(port)", "-sTCP:LISTEN"]).0 == 0
}

func requestMediaAccess(_ mediaType: AVMediaType, label: String) -> Bool {
    switch AVCaptureDevice.authorizationStatus(for: mediaType) {
    case .authorized:
        log("\(label)权限已就绪")
        return true
    case .notDetermined:
        let semaphore = DispatchSemaphore(value: 0)
        var granted = false
        AVCaptureDevice.requestAccess(for: mediaType) { allowed in
            granted = allowed
            semaphore.signal()
        }
        _ = semaphore.wait(timeout: .now() + 60)
        log(granted ? "\(label)权限已授权" : "\(label)权限未授权")
        return granted
    case .denied, .restricted:
        log("\(label)权限被禁用，请在系统设置的隐私与安全性中开启")
        return false
    @unknown default:
        log("无法确认\(label)权限状态")
        return false
    }
}

func openApplication(_ path: String, processName: String, waitSeconds: Int = 20) -> pid_t? {
    if let pid = processId(named: processName) { return pid }
    _ = run("/usr/bin/open", ["-a", path])
    for _ in 0..<waitSeconds {
        if let pid = processId(named: processName) { return pid }
        Thread.sleep(forTimeInterval: 1)
    }
    return nil
}

var assistantProcess: Process?

func launchAssistant() {
    guard assistantProcess == nil || assistantProcess?.isRunning == false else { return }
    guard !FileManager.default.fileExists(atPath: stopSentinelPath) else { return }
    let startScript = projectDirectory + "/scripts/start.sh"
    guard FileManager.default.isExecutableFile(atPath: startScript) else {
        log("启动脚本不存在或不可执行：\(startScript)")
        return
    }

    let process = Process()
    process.executableURL = URL(fileURLWithPath: "/bin/bash")
    process.arguments = [startScript]
    process.currentDirectoryURL = URL(fileURLWithPath: projectDirectory)

    if !FileManager.default.fileExists(atPath: serviceLogPath) {
        FileManager.default.createFile(atPath: serviceLogPath, contents: nil)
    }
    if let output = try? FileHandle(forWritingTo: URL(fileURLWithPath: serviceLogPath)) {
        _ = try? output.seekToEnd()
        process.standardOutput = output
        process.standardError = output
    }

    process.terminationHandler = { terminated in
        log("语音助手启动进程已退出 (code: \(terminated.terminationStatus))")
    }

    do {
        try process.run()
        assistantProcess = process
        log("已直接启动语音助手 (PID: \(process.processIdentifier))")
    } catch {
        log("直接启动语音助手失败：\(error.localizedDescription)")
    }
}

func stopManagedServices() {
    for port in [18790, 17889] {
        let result = run("/usr/sbin/lsof", ["-tiTCP:\(port)", "-sTCP:LISTEN"])
        for line in result.1.split(separator: "\n") {
            let pid = String(line).trimmingCharacters(in: .whitespacesAndNewlines)
            if !pid.isEmpty { _ = run("/bin/kill", ["-TERM", pid]) }
        }
    }
    _ = run("/usr/bin/osascript", ["-e", "quit app \"assistant_overlay\""])
}

func ensureGateway() -> Bool {
    if portReady(18789) { return true }
    _ = run("/bin/launchctl", ["kickstart", "gui/\(getuid())/ai.openclaw.gateway"])
    for _ in 0..<45 {
        if portReady(18789) { return true }
        Thread.sleep(forTimeInterval: 1)
    }
    return false
}

log("自动启动守护程序已启动")
_ = requestMediaAccess(.audio, label: "麦克风")
_ = requestMediaAccess(.video, label: "摄像头")
var lastControlCenterPID: pid_t?
var backendWasReady = false
var overlayWasReady = false
var intentionalStopWasActive = false

while true {
    let gatewayReady = ensureGateway()
    if !gatewayReady {
        log("OpenClaw Gateway 未就绪，10 秒后重试")
        Thread.sleep(forTimeInterval: 10)
        continue
    }

    if let controlPID = openApplication("/Applications/control_center.app", processName: "control_center") {
        if lastControlCenterPID != controlPID {
            log("Control Center 已就绪 (PID: \(controlPID))")
            lastControlCenterPID = controlPID
        }
    } else {
        log("Control Center 启动失败")
    }

    let intentionallyStopped = FileManager.default.fileExists(atPath: stopSentinelPath)
    if intentionallyStopped {
        if !intentionalStopWasActive {
            log("检测到用户主动停止标记，暂停语音助手自动恢复")
            intentionalStopWasActive = true
        }
        if portReady(18790) || portReady(17889) { stopManagedServices() }
        backendWasReady = false
        overlayWasReady = false
    } else {
        if intentionalStopWasActive {
            log("用户主动停止标记已解除，恢复语音助手")
            intentionalStopWasActive = false
        }

        if !portReady(18790) {
            if backendWasReady { log("检测到语音助手离线，正在自动恢复") }
            backendWasReady = false
            launchAssistant()
            for _ in 0..<90 {
                if portReady(18790) { break }
                if assistantProcess?.isRunning == false { break }
                Thread.sleep(forTimeInterval: 1)
            }
        }

        if portReady(18790) {
            if !backendWasReady { log("语音助手已就绪（127.0.0.1:18790）") }
            backendWasReady = true

            if !portReady(17889) {
                if overlayWasReady { log("检测到 Overlay 离线，正在自动恢复") }
                overlayWasReady = false
                _ = openApplication("/Applications/assistant_overlay.app", processName: "assistant_overlay")
            }
            if portReady(17889) {
                if !overlayWasReady { log("Overlay 已就绪（127.0.0.1:17889）") }
                overlayWasReady = true
            }
        } else {
            backendWasReady = false
        }
    }

    if processId(named: "control_center") == nil { lastControlCenterPID = nil }
    Thread.sleep(forTimeInterval: 5)
}
