// The notepad: notes typed during a meeting that isn't recorded (a client visit, a call on the
// phone…). Saved as you type in a meeting folder (meeting.json "my_notes", "notepad": true); then
// "Organise" has the engine put them in order (`hesper organize`): topics, decisions, questions,
// to-dos. What was typed is always kept as typed, under the organised notes.

import AppKit
import SwiftUI

/// What the notepad window holds; saved a moment after each change, and when the window closes.
@MainActor
final class NotepadDraft: ObservableObject {
    @Published var title: String { didSet { if title != oldValue { saveSoon() } } }
    @Published var text: String { didSet { if text != oldValue { saveSoon() } } }
    @Published private(set) var id: Meeting.ID?
    @Published private(set) var saved = true
    let event: CalendarEvent?
    private weak var model: AppModel?
    private var pending: DispatchWorkItem?

    init(model: AppModel, id: Meeting.ID?) {
        self.model = model
        self.id = id
        let m = id.flatMap { model.meeting($0) }
        title = m.map { $0.info?.title ?? $0.notes?.title ?? "" } ?? ""
        text = m?.typedNotes ?? ""
        event = m?.info?.calendar ?? (id == nil && model.settings.useCalendar ? model.currentEvent : nil)
        if id == nil, let event { title = event.title }
    }

    var isEmpty: Bool { text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    private func saveSoon() {
        saved = false
        pending?.cancel()
        let work = DispatchWorkItem { [weak self] in Task { @MainActor in self?.save() } }
        pending = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8, execute: work)
    }

    /// Writes what's typed; the meeting folder is made at the first typed line.
    func save(final: Bool = false) {
        pending?.cancel()
        guard let model else { return }
        if id == nil {
            guard !isEmpty else { saved = true; return }
            id = model.createNotepad(title: title, event: event)
        }
        if let id { model.saveNotepad(id, title: title, text: text, final: final) }
        saved = true
    }

    /// The window is closing: keep what's typed, or leave nothing behind if nothing was.
    func finish() {
        save(final: true)
        if let id, isEmpty { model?.dropEmptyNotepad(id) }
    }

    func organize() {
        save(final: true)
        guard let model, let id, !isEmpty else { return }
        model.enqueue(.organize(id))
    }
}

struct NotepadWindow: View {
    @EnvironmentObject var model: AppModel
    @ObservedObject var draft: NotepadDraft
    var close: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 4) {
                TextField("Title (optional)", text: $draft.title)
                    .textFieldStyle(.plain)
                    .font(.title3.weight(.semibold))
                if let e = draft.event {
                    Label(e.title + " · " + e.start.local(date: .omitted, time: .shortened), systemImage: "calendar")
                        .font(.caption).foregroundColor(.secondary).lineLimit(1)
                }
            }
            .padding(.horizontal, 16).padding(.top, 14).padding(.bottom, 10)
            Divider()
            ZStack(alignment: .topLeading) {
                TextEditor(text: $draft.text)
                    .font(.body)
                    .scrollContentBackground(.hidden)
                    .padding(.horizontal, 11).padding(.vertical, 8)
                if draft.text.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Type as you go — short lines, abbreviations and arrows are fine.")
                        Text("Start a line with [ ] for one of your to-dos.")
                        Text("Nothing is recorded: Hesper only puts what you type in order.").padding(.top, 8)
                    }
                    .font(.body).foregroundColor(.secondary)
                    .padding(.horizontal, 16).padding(.vertical, 8)
                    .allowsHitTesting(false)
                }
            }
            Divider()
            HStack(spacing: 10) {
                Image(systemName: draft.saved ? "checkmark.circle" : "ellipsis.circle").foregroundColor(.secondary)
                Text(draft.saved ? tr("Saved") : tr("Saving…")).font(.caption).foregroundColor(.secondary)
                Spacer()
                Button("Close") { close() }
                    .help("Your notes are kept as typed; you can organise them later from the meeting")
                Button {
                    draft.organize()
                    if let id = draft.id {
                        close()
                        Windows.showMeeting(id, model: model)
                    }
                } label: {
                    Label(organized ? tr("Organise again") : tr("Organise my notes"), systemImage: "sparkles")
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.return, modifiers: .command)
                .disabled(draft.isEmpty || model.phase != .ready)
                .help("Topics gathered, decisions, open questions and to-dos (⌘↩). What you typed is kept as typed.")
            }
            .padding(12)
        }
        .frame(minWidth: 420, minHeight: 360)
    }

    private var organized: Bool { draft.id.flatMap { model.meeting($0)?.notes } != nil }
}
