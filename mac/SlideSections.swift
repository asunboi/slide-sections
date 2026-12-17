import Cocoa
import WebKit
import UniformTypeIdentifiers

// Native window, file dialogs, and lifecycle for the local footer builder.
final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate,
    WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    var window: NSWindow!
    var webView: WKWebView!
    var engine: Process?
    var startupTimer: Timer?
    var startedAt = Date()
    var serverURL: URL?
    var loadingLabel: NSTextField!
    var progress: NSProgressIndicator!
    var quitting = false
    let runtimeDirectory = FileManager.default.temporaryDirectory.appendingPathComponent("slide-sections-mac-" + UUID().uuidString)
    struct Destination { let temporary: URL; let chosen: URL; let download: WKDownload }
    var downloads: [ObjectIdentifier: Destination] = [:]

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        setupMenus()
        setupWindow()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        startEngine()
    }

    func setupWindow(autosaveName: String = "SlideSectionsMainWindow") {
        let content = NSRect(x: 0, y: 0, width: 1280, height: 850)
        window = NSWindow(contentRect: content, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Slide Sections"
        window.subtitle = "Scientific slide editor"
        window.minSize = NSSize(width: 720, height: 500)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.setFrameAutosaveName(autosaveName)
        // A saved frame may belong to a larger or disconnected display.
        if let visible = (window.screen ?? NSScreen.main)?.visibleFrame, !visible.contains(window.frame) {
            var frame = window.frame
            frame.size.width = min(frame.width, visible.width)
            frame.size.height = min(frame.height, visible.height)
            frame.origin.x = max(visible.minX, min(frame.minX, visible.maxX - frame.width))
            frame.origin.y = max(visible.minY, min(frame.minY, visible.maxY - frame.height))
            window.setFrame(frame, display: false)
        }
        window.backgroundColor = NSColor(calibratedRed: 0.969, green: 0.973, blue: 0.957, alpha: 1)
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        configuration.userContentController.addUserScript(WKUserScript(source: "window.slideSectionsNative = true;", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        // The restored window can differ from the initial 1280 × 850 content rect.
        // Pin the editor to the real content area, including after zoom and resize.
        let host = window.contentView!
        webView = WKWebView(frame: host.bounds, configuration: configuration)
        webView.translatesAutoresizingMaskIntoConstraints = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.isHidden = true
        host.addSubview(webView)
        loadingLabel = NSTextField(labelWithString: "Starting Slide Sections…")
        loadingLabel.font = .systemFont(ofSize: 18, weight: .medium)
        loadingLabel.alignment = .center
        loadingLabel.translatesAutoresizingMaskIntoConstraints = false
        progress = NSProgressIndicator()
        progress.style = .spinning
        progress.translatesAutoresizingMaskIntoConstraints = false
        host.addSubview(loadingLabel)
        host.addSubview(progress)
        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: host.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: host.trailingAnchor),
            webView.topAnchor.constraint(equalTo: host.topAnchor),
            webView.bottomAnchor.constraint(equalTo: host.bottomAnchor),
            loadingLabel.centerXAnchor.constraint(equalTo: host.centerXAnchor),
            loadingLabel.centerYAnchor.constraint(equalTo: host.centerYAnchor),
            progress.centerXAnchor.constraint(equalTo: loadingLabel.centerXAnchor),
            progress.bottomAnchor.constraint(equalTo: loadingLabel.topAnchor, constant: -18)
        ])
        progress.startAnimation(nil)
    }

    func setupMenus() {
        let main = NSMenu()
        let appRoot = NSMenuItem()
        main.addItem(appRoot)
        let app = NSMenu(title: "Slide Sections")
        appRoot.submenu = app
        app.addItem(withTitle: "About Slide Sections", action: #selector(showAbout), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "Hide Slide Sections", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(.separator())
        app.addItem(withTitle: "Quit Slide Sections", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let fileRoot = NSMenuItem()
        main.addItem(fileRoot)
        let file = NSMenu(title: "File")
        fileRoot.submenu = file
        file.addItem(withTitle: "Open PowerPoint…", action: #selector(openPresentation), keyEquivalent: "o")
        file.addItem(withTitle: "Export PowerPoint…", action: #selector(exportPresentation), keyEquivalent: "s")
        file.addItem(.separator())
        file.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        let editRoot = NSMenuItem()
        main.addItem(editRoot)
        let edit = NSMenu(title: "Edit")
        editRoot.submenu = edit
        edit.addItem(withTitle: "Undo Change", action: #selector(undoSection), keyEquivalent: "z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        let windowRoot = NSMenuItem()
        main.addItem(windowRoot)
        let windowMenu = NSMenu(title: "Window")
        windowRoot.submenu = windowMenu
        windowMenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "Zoom", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        NSApp.windowsMenu = windowMenu
        for menu in [app, file, edit] {
            for item in menu.items {
                if let action = item.action, [#selector(showAbout), #selector(openPresentation), #selector(exportPresentation), #selector(undoSection)].contains(action) { item.target = self }
            }
        }
        NSApp.mainMenu = main
    }

    @objc func showAbout() {
        NSApp.orderFrontStandardAboutPanel(options: [
            .applicationName: "Slide Sections",
            .applicationVersion: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "2.0.0",
            .version: Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "6",
            .credits: NSAttributedString(string: "Edit figures, click builds and section footers.\nEverything is processed on this Mac.")
        ])
    }
    @objc func openPresentation() { webView.evaluateJavaScript("document.getElementById('file')?.click()") }
    @objc func exportPresentation() { webView.evaluateJavaScript("document.getElementById('export')?.click()") }
    @objc func undoSection() { webView.evaluateJavaScript("if(document.activeElement?.matches('input,textarea') && document.queryCommandEnabled('undo')) document.execCommand('undo'); else document.getElementById('undo')?.click()") }

    func findPython() -> URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        let candidates = ["/usr/bin/python3", "/opt/homebrew/bin/python3", "/usr/local/bin/python3",
                          home + "/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"]
        // On this Mac the developer tools' Python is already installed. Avoid triggering
        // the OS developer-tool installer on Macs where /usr/bin/python3 is only a shim.
        return candidates.first(where: { path in
            guard FileManager.default.isExecutableFile(atPath: path) else { return false }
            if path == "/usr/bin/python3" {
                return FileManager.default.fileExists(atPath: "/Library/Developer/CommandLineTools/usr/bin/python3") || FileManager.default.fileExists(atPath: "/Applications/Xcode.app")
            }
            return true
        }).map { URL(fileURLWithPath: $0) }
    }

    func startEngine() {
        guard let resource = Bundle.main.resourceURL?.appendingPathComponent("server/app.py"), let python = findPython() else {
            showStartupError("Python 3.9 or newer is required. Install Python from python.org, then reopen Slide Sections.")
            return
        }
        do {
            try FileManager.default.createDirectory(at: runtimeDirectory, withIntermediateDirectories: true)
            let logURL = runtimeDirectory.appendingPathComponent("engine.log")
            FileManager.default.createFile(atPath: logURL.path, contents: nil)
            let log = try FileHandle(forWritingTo: logURL)
            let process = Process()
            process.executableURL = python
            process.arguments = [resource.path, "--no-browser", "--port", "8876", "--ready-file", runtimeDirectory.appendingPathComponent("ready.json").path, "--parent-pid", String(ProcessInfo.processInfo.processIdentifier)]
            process.currentDirectoryURL = resource.deletingLastPathComponent()
            var env = ProcessInfo.processInfo.environment
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTHONUNBUFFERED"] = "1"
            process.environment = env
            process.standardOutput = log
            process.standardError = log
            process.terminationHandler = { [weak self] child in
                DispatchQueue.main.async {
                    guard let self = self, !self.quitting else { return }
                    self.startupTimer?.invalidate()
                    self.showStartupError("The local engine stopped. Quit and reopen Slide Sections.\n\n" + self.logTail())
                }
            }
            engine = process
            try process.run()
            startedAt = Date()
            startupTimer = Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { [weak self] _ in self?.checkReadiness() }
        } catch {
            showStartupError(error.localizedDescription)
        }
    }

    func checkReadiness() {
        if let data = try? Data(contentsOf: runtimeDirectory.appendingPathComponent("ready.json")),
           let object = try? JSONSerialization.jsonObject(with: data) as? [String: String],
           let address = object["url"], let url = URL(string: address), url.host == "127.0.0.1" {
            startupTimer?.invalidate()
            serverURL = url
            webView.load(URLRequest(url: url))
        } else if Date().timeIntervalSince(startedAt) > 20 {
            startupTimer?.invalidate()
            showStartupError("The local engine did not start.\n\n" + logTail())
        }
    }
    func logTail() -> String {
        let text = (try? String(contentsOf: runtimeDirectory.appendingPathComponent("engine.log"), encoding: .utf8)) ?? ""
        return String(text.suffix(1500))
    }
    func showStartupError(_ message: String) {
        progress?.stopAnimation(nil)
        loadingLabel?.stringValue = "Slide Sections could not start"
        let alert = NSAlert()
        alert.messageText = "Could not start Slide Sections"
        alert.informativeText = message
        alert.addButton(withTitle: "Quit")
        alert.beginSheetModal(for: window) { _ in NSApp.terminate(nil) }
    }
    func notify(_ message: String, error: Bool = false) {
        guard let data = try? JSONSerialization.data(withJSONObject: [message]), let encoded = String(data: data, encoding: .utf8) else { return }
        webView.evaluateJavaScript("if (typeof toast === 'function') toast((" + encoded + ")[0], " + String(error) + ")")
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        progress.stopAnimation(nil)
        progress.isHidden = true
        loadingLabel.isHidden = true
        webView.isHidden = false
        window.makeFirstResponder(webView)
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled { showStartupError(error.localizedDescription) }
    }
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigationAction.shouldPerformDownload { decisionHandler(.download); return }
        guard let url = navigationAction.request.url else { decisionHandler(.cancel); return }
        if url.host == serverURL?.host && url.port == serverURL?.port && url.scheme == "http" {
            decisionHandler(.allow)
        } else if url.scheme == "blob" || url.absoluteString == "about:blank" {
            decisionHandler(.allow)
        } else {
            decisionHandler(.cancel)
            if navigationAction.navigationType == .linkActivated && ["https", "http"].contains(url.scheme ?? "") { NSWorkspace.shared.open(url) }
        }
    }
    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(navigationResponse.canShowMIMEType ? .allow : .download)
    }
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.title = "Open a PowerPoint, project or figure"
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.allowedContentTypes = [UTType(filenameExtension: "pptx") ?? .data, .json, .png, .jpeg]
        panel.beginSheetModal(for: window) { response in completionHandler(response == .OK ? panel.urls : nil) }
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        let safeName = URL(fileURLWithPath: suggestedFilename).lastPathComponent
        panel.title = "Save " + (safeName.hasSuffix(".json") ? "Editing Project" : "PowerPoint")
        panel.nameFieldStringValue = safeName
        panel.canCreateDirectories = true
        let ext = URL(fileURLWithPath: safeName).pathExtension
        if let type = UTType(filenameExtension: ext) { panel.allowedContentTypes = [type] }
        panel.beginSheetModal(for: window) { [weak self] result in
            guard let self = self, result == .OK, let chosen = panel.url else { completionHandler(nil); return }
            let temporary = self.runtimeDirectory.appendingPathComponent(UUID().uuidString + ".download")
            self.downloads[ObjectIdentifier(download)] = Destination(temporary: temporary, chosen: chosen, download: download)
            completionHandler(temporary)
        }
    }
    func downloadDidFinish(_ download: WKDownload) {
        guard let destination = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
        do {
            if FileManager.default.fileExists(atPath: destination.chosen.path) {
                try Data(contentsOf: destination.temporary).write(to: destination.chosen, options: .atomic)
                try? FileManager.default.removeItem(at: destination.temporary)
            } else {
                try FileManager.default.moveItem(at: destination.temporary, to: destination.chosen)
            }
            notify("Saved " + destination.chosen.lastPathComponent)
        } catch {
            notify("Could not save: " + error.localizedDescription, error: true)
        }
    }
    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        let destination = downloads.removeValue(forKey: ObjectIdentifier(download))
        if let temporary = destination?.temporary { try? FileManager.default.removeItem(at: temporary) }
        if (error as NSError).code != NSURLErrorCancelled { notify("Export failed: " + error.localizedDescription, error: true) }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        quitting = true
        startupTimer?.invalidate()
        if let engine = engine, engine.isRunning { engine.interrupt() }
        try? FileManager.default.removeItem(at: runtimeDirectory)
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.run()
