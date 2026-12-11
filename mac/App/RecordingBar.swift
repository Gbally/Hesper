// A small bar that floats over every window while recording (Settings → Recording, off by
// default): the timer, Pause and Stop, for when the menu bar icon is out of reach (a small screen,
// an app with many menus, the notch). Click the timer to open Hesper's window; drag the grip to
// move it (it stays where it was put); the arrow makes it smaller. Asks macOS to keep it out of
// screen sharing and screenshots.

import AppKit
import SwiftUI

@MainActor
enum RecordingBar {
    private static var panel: NSPanel?
    private static let frameKey = "RecordingBar"

    /// Shows it while recording when the setting is on, hides it otherwise.
    static func sync(_ model: AppModel) {
        let show = model.settings.recordingBar && model.isRecording
        if show, panel == nil {
            let p = make(model)
            panel = p
            p.orderFrontRegardless()  // without taking the focus from the call
        } else if !show, let p = panel {
            p.saveFrame(usingName: frameKey)
            p.orderOut(nil)
            panel = nil
        }
    }

    private static func make(_ model: AppModel) -> NSPanel {
        let host = BarHost(rootView: AnyView(RecordingBarView().environmentObject(model)))
        let size = host.fittingSize
        let p = NSPanel(contentRect: NSRect(origin: .zero, size: size),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.contentView = host
        p.isFloatingPanel = true
        p.level = .floating
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        p.hidesOnDeactivate = false
        p.isReleasedWhenClosed = false
        p.backgroundColor = .clear
        p.isOpaque = false
        p.hasShadow = true
        p.sharingType = .none  // not in screen sharing / screenshots, where the sharing app respects it
        // Where it was last time, if that's still on a screen; else top right, under the menu bar.
        if !p.setFrameUsingName(frameKey) || !NSScreen.screens.contains(where: { $0.visibleFrame.intersects(p.frame) }) {
            let screen = (NSScreen.screens.first ?? NSScreen.main)?.visibleFrame ?? .zero
            p.setFrameOrigin(NSPoint(x: screen.maxX - size.width - 16, y: screen.maxY - size.height - 10))
        }
        p.setContentSize(size)
        p.setFrameAutosaveName(frameKey)
        return p
    }

    /// The bar's width follows its content (smaller / with buttons), keeping its left edge.
    fileprivate static func resize() {
        guard let p = panel, let host = p.contentView else { return }
        let size = host.fittingSize
        p.setFrame(NSRect(x: p.frame.minX, y: p.frame.maxY - size.height, width: size.width, height: size.height), display: true)
    }
}

/// Buttons work on the first click, without Hesper coming to the front.
private final class BarHost: NSHostingView<AnyView> {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

private struct RecordingBarView: View {
    @EnvironmentObject var model: AppModel
    @AppStorage("recordingBarSmall") private var small = false

    var body: some View {
        HStack(spacing: 10) {
            Grip().frame(width: 10, height: 18).help("Drag to move")
            Button { Windows.showMain(model) } label: {
                HStack(spacing: 6) {
                    if model.isPaused {
                        Image(systemName: "pause.circle.fill").foregroundColor(.orange)
                    } else if model.micIgnored {
                        Image(systemName: "mic.slash.fill").foregroundColor(.orange)
                    } else {
                        Circle().fill(Brand.recording).frame(width: 9, height: 9)
                    }
                    Text(formatDuration(model.elapsed)).font(.system(size: 13, weight: .semibold, design: .monospaced))
                }
                .contentShape(Rectangle())
            }
            .help("Open Hesper")
            if !small {
                Button { model.togglePause() } label: {
                    Image(systemName: model.isPaused ? "play.fill" : "pause.fill").frame(width: 16)
                }
                .help(model.isPaused ? tr("Resume") : tr("Pause"))
                Button { model.toggleMicIgnore() } label: {
                    Image(systemName: model.micIgnored ? "mic.slash.fill" : "mic.fill")
                        .foregroundColor(model.micIgnored ? .orange : .white).frame(width: 16)
                }
                .help(model.micIgnored ? tr("Use my mic again") : tr("Ignore my mic"))
                Button { model.stopRecording() } label: {
                    Image(systemName: "stop.fill").foregroundColor(Brand.recording).frame(width: 16)
                }
                .help("Stop & create notes")
            }
            Button { small.toggle() } label: {
                Image(systemName: small ? "chevron.right" : "chevron.left").font(.system(size: 10, weight: .bold)).frame(width: 12)
            }
            .help(small ? tr("Show Pause and Stop") : tr("Make smaller"))
        }
        .buttonStyle(.plain)
        .foregroundColor(.white)
        .padding(.leading, 8).padding(.trailing, 12).padding(.vertical, 7)
        .background(Capsule().fill(Brand.duskInk.opacity(0.94)))
        .overlay(Capsule().strokeBorder(Brand.eveningStar.opacity(0.35), lineWidth: 1))
        .fixedSize()
        .padding(1)  // the border stays inside the window
        .onChange(of: small) { _ in DispatchQueue.main.async { RecordingBar.resize() } }
        .environment(\.locale, AppLanguage.locale)
    }
}

/// Six dots: press and drag to move the bar.
private struct Grip: NSViewRepresentable {
    func makeNSView(context: Context) -> GripView { GripView() }
    func updateNSView(_ view: GripView, context: Context) {}

    final class GripView: NSView {
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
        override func resetCursorRects() { addCursorRect(bounds, cursor: .openHand) }
        override func draw(_ dirtyRect: NSRect) {
            NSColor.white.withAlphaComponent(0.45).setFill()
            for row in 0..<3 {
                for col in 0..<2 {
                    let x = bounds.midX - 3.5 + CGFloat(col) * 5, y = bounds.midY - 6.5 + CGFloat(row) * 5
                    NSBezierPath(ovalIn: NSRect(x: x, y: y, width: 2.5, height: 2.5)).fill()
                }
            }
        }
    }
}
