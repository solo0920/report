import AppKit
import SwiftUI

// MARK: - JSON contract (schema 1.0, see scripts/reportctl.py)

struct ServiceStatus: Decodable {
    let installed: Bool?
    let loaded: Bool?
    let state: String
    let phase: String?
    let mode: String?
    let port: Int?
    let pid: Int?
    let uptime: String?
    let uptimeSeconds: Int?
    let healthy: Bool
    let healthDetail: String?
    let loginEnabled: Bool?
    let lastExitCode: Int?
    let runs: Int?
    let logFile: String?
}

struct PipelineStatus: Decodable {
    let state: String
    let phase: String?
    let pipeline: String?
    let status: String?
    let runId: String?
    let currentStep: String?
    let startedAt: String?
    let endedAt: String?
    let ageSeconds: Int?
    let recentFailures: Int?
}

struct DataStatus: Decodable {
    let state: String
    let phase: String?
    let lastModified: String?
    let ageHours: Double?
    let stale: Bool?
    let staleAfterHours: Double?
    let filesPresent: Int?
    let filesTotal: Int?
    let missing: [String]?
}

struct BundleStatus: Decodable {
    let ready: Bool
    let version: String?
    let path: String?
    let files: Int?
    let generatedAt: String?
    let dataAsOf: String?
    let error: String?
}

struct StatusPayload: Decodable {
    let schemaVersion: String?
    let overall: String
    let checkedAt: String?
    let web: ServiceStatus
    let demo: ServiceStatus
    let pipeline: PipelineStatus
    let data: DataStatus
    let bundle: BundleStatus
    let logFile: String?
    let lastError: String?
    let lastErrorService: String?
}

// MARK: - Status tone

enum StatusTone {
    case ok
    case warning
    case error
    case processing
    case idle

    var color: Color {
        switch self {
        case .ok:
            return .green
        case .warning:
            return .orange
        case .error:
            return .red
        case .processing:
            return .blue
        case .idle:
            return .secondary
        }
    }
}

enum ControlError: LocalizedError {
    case message(String)
    case timeout

    var errorDescription: String? {
        switch self {
        case .message(let text):
            return text
        case .timeout:
            return "reportctl timed out"
        }
    }
}

// MARK: - Model

@MainActor
final class StatusModel: ObservableObject {
    @Published var status: StatusPayload?
    @Published var errorMessage: String?
    @Published var isRefreshing = false
    @Published var isRestarting = false
    @Published var isCopyingDiagnostics = false
    @Published var actionMessage: String?
    @Published var lastUpdated: Date?
    @Published var logsText: String?
    @Published var logsError: String?
    @Published var showLogs = false
    @Published var isLoadingLogs = false
    @Published var logsService = "web"
    @Published var launchAtLogin = true
    @Published var isChangingLaunchAtLogin = false
    @Published var webLoginAtLogin = true
    @Published var isChangingWebLogin = false

    private let repoPath: String
    private var pythonPath: String

    init() {
        let configured = ProcessInfo.processInfo.environment["REPORT_REPO_DIR"] ?? ""
        if configured.isEmpty {
            repoPath = FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("projects/report").path
        } else {
            repoPath = configured
        }
        let venv = "\(repoPath)/.venv/bin/python"
        pythonPath = FileManager.default.isExecutableFile(atPath: venv)
            ? venv
            : "/usr/bin/python3"
        // One initial snapshot for the menu bar icon. The full status is
        // refreshed when the menu opens (ContentView.onAppear) and after
        // actions, instead of polling in the background.
        Task { [weak self] in
            await self?.refresh()
            await self?.refreshLaunchAtLogin()
        }
    }

    static let appIcon: NSImage? = {
        let bundle = Bundle.main
        let url = bundle.url(forResource: "menubar", withExtension: "svg")
            ?? bundle.url(forResource: "favicon", withExtension: "svg")
        guard let url, let image = NSImage(contentsOf: url) else {
            return nil
        }
        image.size = NSSize(width: 18, height: 18)
        image.isTemplate = false
        return image
    }()

    var overallColor: Color {
        switch status?.overall {
        case "ok":
            return .green
        case "starting":
            return .orange
        case "degraded":
            return .yellow
        case "down":
            return .red
        default:
            return .secondary
        }
    }

    var overallLabel: String {
        status?.overall.uppercased() ?? "UNKNOWN"
    }

    func refresh() async {
        guard !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        do {
            let data = try await runCLI(["status", "--json"], timeout: 12)
            let decoder = JSONDecoder()
            decoder.keyDecodingStrategy = .convertFromSnakeCase
            let decoded = try decoder.decode(StatusPayload.self, from: data)
            status = decoded
            webLoginAtLogin = decoded.web.loginEnabled ?? true
            errorMessage = nil
            lastUpdated = Date()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func restart() async {
        guard !isRestarting else { return }
        isRestarting = true
        actionMessage = nil
        defer { isRestarting = false }
        do {
            let data = try await runCLI(
                ["restart", "web", "--json", "--wait"], timeout: 240
            )
            let object = try? JSONSerialization.jsonObject(with: data)
            let payload = object as? [String: Any]
            if let healthy = payload?["healthy"] as? Bool, healthy {
                actionMessage = "Web restarted."
            } else {
                actionMessage = "Web restart requested."
            }
            await refresh()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func loadLogs(service: String) async throws -> String {
        let data = try await runCLI(
            ["logs", "--service", service, "--tail", "240"], timeout: 10
        )
        return String(data: data, encoding: .utf8) ?? ""
    }

    func openLogs() async {
        guard !isLoadingLogs else { return }
        isLoadingLogs = true
        defer { isLoadingLogs = false }
        do {
            logsText = try await loadLogs(service: logsService)
            logsError = nil
            showLogs = true
        } catch {
            logsText = nil
            logsError = error.localizedDescription
            showLogs = true
        }
    }

    func reloadLogs() async {
        guard !isLoadingLogs else { return }
        isLoadingLogs = true
        defer { isLoadingLogs = false }
        do {
            logsText = try await loadLogs(service: logsService)
            logsError = nil
        } catch {
            logsText = nil
            logsError = error.localizedDescription
        }
    }

    func copyDiagnostics() async {
        guard !isCopyingDiagnostics else { return }
        isCopyingDiagnostics = true
        actionMessage = nil
        defer { isCopyingDiagnostics = false }
        do {
            let data = try await runCLI(["diagnostics", "--json"], timeout: 20)
            let text = String(data: data, encoding: .utf8) ?? ""
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(text, forType: .string)
            actionMessage = "Diagnostics copied."
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func openConsole() {
        let port = status?.web.port ?? 8787
        guard let url = URL(string: "http://127.0.0.1:\(port)/") else {
            return
        }
        NSWorkspace.shared.open(url)
    }

    func refreshLaunchAtLogin() async {
        do {
            let data = try await runProcess(
                executable: "/bin/launchctl",
                arguments: ["print-disabled", "gui/\(getuid())"],
                timeout: 5,
                toolName: "launchctl"
            )
            let text = String(data: data, encoding: .utf8) ?? ""
            launchAtLogin = text.range(
                of: "\"com.report.menubar\"\\s*=>\\s*disabled",
                options: .regularExpression
            ) == nil
        } catch {
            launchAtLogin = true
        }
    }

    func setLaunchAtLogin(_ enabled: Bool) async {
        guard !isChangingLaunchAtLogin else { return }
        isChangingLaunchAtLogin = true
        actionMessage = nil
        defer { isChangingLaunchAtLogin = false }
        do {
            _ = try await runProcess(
                executable: "/bin/launchctl",
                arguments: [
                    enabled ? "enable" : "disable",
                    "gui/\(getuid())/com.report.menubar",
                ],
                timeout: 5,
                toolName: "launchctl"
            )
            launchAtLogin = enabled
            actionMessage = enabled
                ? "Launch at login enabled."
                : "Launch at login disabled."
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    func setWebLoginAtLogin(_ enabled: Bool) async {
        guard !isChangingWebLogin else { return }
        isChangingWebLogin = true
        actionMessage = nil
        defer { isChangingWebLogin = false }
        do {
            _ = try await runCLI(
                ["login", "web", enabled ? "on" : "off", "--json"],
                timeout: 10
            )
            webLoginAtLogin = enabled
            actionMessage = enabled
                ? "Web will start at login."
                : "Web will not start at login."
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func runCLI(_ arguments: [String], timeout: TimeInterval) async throws -> Data {
        var environment = ProcessInfo.processInfo.environment
        environment["REPORT_REPO_DIR"] = repoPath
        environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        return try await runProcess(
            executable: pythonPath,
            arguments: ["\(repoPath)/scripts/reportctl.py"] + arguments,
            timeout: timeout,
            environment: environment,
            toolName: "reportctl"
        )
    }

    private func runProcess(
        executable: String,
        arguments: [String],
        timeout: TimeInterval,
        environment: [String: String]? = nil,
        toolName: String
    ) async throws -> Data {
        try await withCheckedThrowingContinuation { continuation in
            DispatchQueue.global(qos: .utility).async {
                let process = Process()
                process.executableURL = URL(fileURLWithPath: executable)
                process.arguments = arguments
                if let environment {
                    process.environment = environment
                }

                let stdout = Pipe()
                let stderr = Pipe()
                process.standardOutput = stdout
                process.standardError = stderr

                do {
                    try process.run()
                } catch {
                    continuation.resume(throwing: error)
                    return
                }

                let deadline = Date().addingTimeInterval(timeout)
                while process.isRunning && Date() < deadline {
                    Thread.sleep(forTimeInterval: 0.1)
                }
                if process.isRunning {
                    process.terminate()
                    process.waitUntilExit()
                    continuation.resume(throwing: ControlError.timeout)
                    return
                }

                let output = stdout.fileHandleForReading.readDataToEndOfFile()
                let errorOutput = stderr.fileHandleForReading.readDataToEndOfFile()
                if process.terminationStatus != 0 {
                    let message = String(data: errorOutput, encoding: .utf8)?
                        .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
                    continuation.resume(
                        throwing: ControlError.message(
                            message.isEmpty
                                ? "\(toolName) exited \(process.terminationStatus)"
                                : message
                        )
                    )
                    return
                }
                continuation.resume(returning: output)
            }
        }
    }
}

// MARK: - Views

struct StatusRow: View {
    let title: String
    let value: String
    let tone: StatusTone
    var port: Int? = nil

    var body: some View {
        HStack(spacing: 8) {
            Circle()
                .fill(tone.color)
                .frame(width: 7, height: 7)
            Text(title)
                .font(.system(size: 12, weight: .medium))
                .frame(width: 82, alignment: .leading)
            Text(value)
                .font(.system(size: 12))
                .foregroundStyle(.secondary)
                .lineLimit(1)
            Spacer(minLength: 0)
            if let port {
                Text(":\(port)")
                    .font(.system(size: 11, design: .monospaced))
                    .foregroundStyle(.tertiary)
                    .monospacedDigit()
            }
        }
    }
}

struct ContentView: View {
    @ObservedObject var model: StatusModel

    private func serviceTone(_ phase: String?) -> StatusTone {
        switch phase {
        case "healthy":
            return .ok
        case "starting":
            return .warning
        case "unhealthy":
            return .error
        case "stopped":
            return .idle
        default:
            return .idle
        }
    }

    private func serviceText(_ service: ServiceStatus) -> String {
        var parts = [service.phase ?? service.state]
        if let pid = service.pid {
            parts.append("pid \(pid)")
        }
        if let uptime = service.uptime {
            parts.append("up \(uptime)")
        }
        if let detail = service.healthDetail, !detail.isEmpty, service.phase == "starting" {
            parts.append(detail)
        }
        return parts.joined(separator: " · ")
    }

    private func relativeAge(seconds: Int?) -> String? {
        guard let seconds else { return nil }
        if seconds < 60 {
            return "just now"
        }
        if seconds < 3600 {
            return "\(seconds / 60)m ago"
        }
        if seconds < 86400 {
            return "\(seconds / 3600)h ago"
        }
        return "\(seconds / 86400)d ago"
    }

    private func pipelineText(_ pipeline: PipelineStatus) -> String {
        guard let name = pipeline.pipeline, let status = pipeline.status else {
            return "no runs"
        }
        var parts = [name, status]
        if status == "running", let step = pipeline.currentStep, !step.isEmpty {
            parts.append(step)
        }
        if let age = relativeAge(seconds: pipeline.ageSeconds) {
            parts.append(age)
        }
        if let failures = pipeline.recentFailures, failures > 0, status != "failed" {
            parts.append("\(failures) failed/24h")
        }
        return parts.joined(separator: " · ")
    }

    private func pipelineTone(_ pipeline: PipelineStatus) -> StatusTone {
        switch pipeline.state {
        case "running":
            return .processing
        case "succeeded":
            return .ok
        case "failed":
            return .error
        default:
            return .idle
        }
    }

    private func dataText(_ data: DataStatus) -> String {
        var parts: [String] = []
        if let present = data.filesPresent, let total = data.filesTotal {
            parts.append("\(present)/\(total) files")
        }
        if let hours = data.ageHours {
            if hours < 1 {
                parts.append("\(Int(hours * 60))m ago")
            } else if hours < 48 {
                parts.append("\(Int(hours))h ago")
            } else {
                parts.append("\(Int(hours / 24))d ago")
            }
        }
        if let missing = data.missing, !missing.isEmpty {
            parts.append("missing \(missing.count)")
        }
        if parts.isEmpty {
            parts.append(data.state)
        }
        return parts.joined(separator: " · ")
    }

    private func dataTone(_ data: DataStatus) -> StatusTone {
        switch data.phase {
        case "healthy":
            return .ok
        case "stale":
            return .warning
        case "missing", "unhealthy":
            return .error
        default:
            return .idle
        }
    }

    private func bundleText(_ bundle: BundleStatus) -> String {
        var parts = [bundle.version ?? "bundle"]
        if let files = bundle.files {
            parts.append("\(files) files")
        }
        if !bundle.ready, let error = bundle.error, !error.isEmpty {
            parts.append(error)
        }
        return parts.joined(separator: " · ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Circle()
                    .fill(model.overallColor)
                    .frame(width: 9, height: 9)
                Text("Report")
                    .font(.headline)
                Spacer()
                Text(model.overallLabel)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }

            Divider()

            if let status = model.status {
                StatusRow(
                    title: "Web",
                    value: serviceText(status.web),
                    tone: serviceTone(status.web.phase),
                    port: status.web.port
                )
                StatusRow(
                    title: "Demo",
                    value: serviceText(status.demo),
                    tone: serviceTone(status.demo.phase),
                    port: status.demo.port
                )
                StatusRow(
                    title: "Pipeline",
                    value: pipelineText(status.pipeline),
                    tone: pipelineTone(status.pipeline)
                )
                StatusRow(
                    title: "Data",
                    value: dataText(status.data),
                    tone: dataTone(status.data)
                )
                StatusRow(
                    title: "Report",
                    value: bundleText(status.bundle),
                    tone: status.bundle.ready ? .ok : .error
                )
                if let error = status.lastError {
                    Text("\(status.lastErrorService ?? "web"): \(error)")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            } else if let error = model.errorMessage {
                Text(error)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .lineLimit(3)
            } else {
                HStack(spacing: 6) {
                    ProgressView().controlSize(.small)
                    Text("Loading…").font(.caption).foregroundStyle(.secondary)
                }
            }

            if let error = model.errorMessage, model.status != nil {
                Text(error)
                    .font(.caption2)
                    .foregroundStyle(.red)
                    .lineLimit(2)
            }

            Divider()

            HStack(spacing: 10) {
                Button("Open Console") {
                    model.openConsole()
                }
                Button(model.isRestarting ? "Restarting…" : "Restart Web") {
                    Task { await model.restart() }
                }
                .disabled(model.isRestarting)
            }

            HStack(spacing: 10) {
                Button(model.isLoadingLogs ? "Loading…" : "View Logs") {
                    Task { await model.openLogs() }
                }
                .disabled(model.isLoadingLogs)
                Button(model.isCopyingDiagnostics ? "Copying…" : "Copy Diagnostics") {
                    Task { await model.copyDiagnostics() }
                }
                .disabled(model.isCopyingDiagnostics)
            }

            if let message = model.actionMessage {
                Text(message)
                    .font(.caption2)
                    .foregroundStyle(.green)
            }

            HStack {
                Button("Refresh") {
                    Task { await model.refresh() }
                }
                .disabled(model.isRefreshing)
                Spacer()
                if let updated = model.lastUpdated {
                    Text("Checked \(updated.formatted(date: .omitted, time: .standard))")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }

            Toggle(
                "Launch at login",
                isOn: Binding(
                    get: { model.launchAtLogin },
                    set: { enabled in
                        Task { await model.setLaunchAtLogin(enabled) }
                    }
                )
            )
            .toggleStyle(.checkbox)
            .disabled(model.isChangingLaunchAtLogin)

            Toggle(
                "Start Web at login",
                isOn: Binding(
                    get: { model.webLoginAtLogin },
                    set: { enabled in
                        Task { await model.setWebLoginAtLogin(enabled) }
                    }
                )
            )
            .toggleStyle(.checkbox)
            .disabled(model.isChangingWebLogin)

            Divider()

            Button("Quit") {
                NSApplication.shared.terminate(nil)
            }
        }
        .padding(12)
        .frame(width: 360)
        .sheet(isPresented: $model.showLogs) {
            LogSheet(model: model)
        }
        .onAppear {
            // MenuBarExtra creates the content when the menu opens; refresh
            // on every appearance so the popover is current without a timer.
            Task { await model.refresh() }
        }
    }
}

struct LogSheet: View {
    @ObservedObject var model: StatusModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Service log")
                    .font(.headline)
                Picker("", selection: $model.logsService) {
                    Text("Web").tag("web")
                    Text("Demo").tag("demo")
                }
                .pickerStyle(.segmented)
                .frame(width: 140)
                .onChange(of: model.logsService) { _ in
                    Task { await model.reloadLogs() }
                }
                Spacer()
                Button("Copy") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(model.logsText ?? "", forType: .string)
                }
                Button("Close") {
                    dismiss()
                }
            }
            if let error = model.logsError {
                Text(error)
                    .font(.caption)
                    .foregroundStyle(.red)
            }
            ScrollView {
                Text(model.logsText ?? "No log lines.")
                    .font(.system(.caption, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .frame(minWidth: 720, minHeight: 420)
        }
        .padding(12)
    }
}

@main
@MainActor
struct ReportMenuBarApp: App {
    @StateObject private var model = StatusModel()

    var body: some Scene {
        MenuBarExtra {
            ContentView(model: model)
        } label: {
            ZStack(alignment: .bottomTrailing) {
                if let icon = StatusModel.appIcon {
                    Image(nsImage: icon)
                        .resizable()
                        .interpolation(.high)
                        .frame(width: 18, height: 18)
                } else {
                    Image(systemName: "chart.line.uptrend.xyaxis")
                        .renderingMode(.original)
                        .foregroundStyle(model.overallColor)
                }
                if model.status?.overall != "ok" {
                    Circle()
                        .fill(model.overallColor)
                        .frame(width: 5.5, height: 5.5)
                        .overlay(
                            Circle().stroke(
                                Color(nsColor: .windowBackgroundColor),
                                lineWidth: 1
                            )
                        )
                        .offset(x: 1, y: 1)
                }
            }
            .accessibilityLabel("Report \(model.overallLabel)")
        }
        .menuBarExtraStyle(.window)
    }
}
