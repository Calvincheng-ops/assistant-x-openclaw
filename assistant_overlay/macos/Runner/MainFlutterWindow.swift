import Cocoa
import FlutterMacOS

class MainFlutterWindow: NSWindow {
    private var primaryScreenFrame: NSRect {
        NSScreen.screens.first?.frame ?? NSRect(x: 0, y: 0, width: 1920, height: 1080)
    }

    override func awakeFromNib() {
        let flutterViewController = FlutterViewController()

        self.setFrame(primaryScreenFrame, display: true)
        self.contentViewController = flutterViewController

        flutterViewController.backgroundColor = .clear

        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.level = .floating
        self.collectionBehavior = [.canJoinAllSpaces, .stationary]
        self.ignoresMouseEvents = true
        self.acceptsMouseMovedEvents = false
        self.isReleasedWhenClosed = false

        self.styleMask = [.borderless, .fullSizeContentView]
        self.titlebarAppearsTransparent = true
        self.titleVisibility = .hidden

        RegisterGeneratedPlugins(registry: flutterViewController)

        super.awakeFromNib()
        self.orderFrontRegardless()
    }

    override func setFrame(_ frameRect: NSRect, display flag: Bool) {
        super.setFrame(primaryScreenFrame, display: flag)
    }
}
