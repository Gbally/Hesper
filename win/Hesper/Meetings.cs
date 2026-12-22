using System.Text.Json;
using System.Text.Json.Nodes;

namespace Hesper;

// Shared with the Linux app (linux/Hesper).

/// Meeting folders in the notes folder (as mac/App/Meetings.swift reads them):
///   meeting.json (title, start), mic/system .wav or .caf, transcript.json/.md, notes.json/.md
///   (written by the engine), todo.json (the action items ticked off), error.txt.
static class Meetings
{
    static JsonNode? Read(string folder, string name)
    {
        try { return JsonNode.Parse(File.ReadAllText(Path.Combine(folder, name))); }
        catch (Exception e) when (e is IOException or JsonException or UnauthorizedAccessException) { return null; }
    }

    public static bool HasAudio(string folder) =>
        new[] { "mic.wav", "system.wav", "mic.caf", "system.caf" }.Any(f => File.Exists(Path.Combine(folder, f)));

    public static List<int> Done(string folder) =>
        Read(folder, "todo.json")?.AsArray().Select(n => n?.GetValue<int>() ?? -1).Where(i => i >= 0).ToList() ?? [];

    /// When the meeting took place (not the folder's date: a move to another drive resets that).
    public static DateTime When(string folder) => Date(folder, Read(folder, "meeting.json"), Read(folder, "notes.json"));

    static DateTime Date(string folder, JsonNode? info, JsonNode? notes)
    {
        foreach (var s in new[] { info?["started"]?.GetValue<string>(), notes?["date"]?.GetValue<string>() })
            if (s != null && DateTime.TryParse(s.Length > 19 ? s[..19] : s, out var d)) return d;
        return Directory.GetCreationTime(folder);
    }

    static string Title(JsonNode? info, JsonNode? notes)
    {
        var t = notes?["title"]?.GetValue<string>();
        if (string.IsNullOrWhiteSpace(t)) t = info?["title"]?.GetValue<string>();
        if (string.IsNullOrWhiteSpace(t) && IsNotepad(info, notes))  // a notepad not named yet: its first line
        {
            t = Typed(info).Split('\n').Select(l => l.Trim()).FirstOrDefault(l => l.Length > 0) ?? "";
            if (t.Length > 60) t = t[..60].TrimEnd() + "…";
        }
        return string.IsNullOrWhiteSpace(t) ? "" : t;
    }

    /// Notes typed without recording (the notepad): meeting.json "notepad", or notes it organised.
    static bool IsNotepad(JsonNode? info, JsonNode? notes) =>
        (info?["notepad"] is JsonValue v && v.TryGetValue(out bool on) && on)
        || (notes?["kind"] is JsonValue k && k.TryGetValue(out string? kind) && kind == "notepad");

    /// What was typed in the notepad (meeting.json "my_notes").
    static string Typed(JsonNode? info) => info?["my_notes"] is JsonValue v && v.TryGetValue(out string? s) ? s : "";

    /// Something typed in the notepad (else it isn't listed).
    public static bool HasTyped(string folder) => Typed(Read(folder, "meeting.json")).Trim().Length > 0;

    /// One meeting as the list shows it, with its to-dos (the To-dos tab).
    static JsonObject? Summary(string folder)
    {
        var info = Read(folder, "meeting.json");
        var notes = Read(folder, "notes.json");
        var transcript = File.Exists(Path.Combine(folder, "transcript.json"));
        if (info == null && notes == null && !transcript && !HasAudio(folder)) return null;
        var error = File.Exists(Path.Combine(folder, "error.txt")) ? File.ReadAllText(Path.Combine(folder, "error.txt")).Trim() : null;
        var notepad = IsNotepad(info, notes);
        return new JsonObject
        {
            ["id"] = Path.GetFileName(folder),
            ["title"] = Title(info, notes),
            ["date"] = Date(folder, info, notes).ToString("s"),
            ["duration"] = notepad ? null : notes?["duration"]?.GetValue<double>() ?? info?["duration"]?.GetValue<double>(),
            ["hasNotes"] = notes != null,
            ["notepad"] = notepad,
            ["hasTyped"] = notepad && Typed(info).Trim().Length > 0,
            ["hasTranscript"] = transcript,
            ["hasAudio"] = HasAudio(folder),
            ["error"] = error,
            ["actions"] = notes?["actions"]?.DeepClone() ?? new JsonArray(),
            ["decisions"] = notes?["decisions"]?.DeepClone() ?? new JsonArray(),  // for the week's recap
            ["done"] = new JsonArray(Done(folder).Select(i => (JsonNode)i).ToArray()),
            ["template"] = notes?["template"]?.GetValue<string>() ?? info?["template"]?.GetValue<string>(),
            ["later"] = File.Exists(Path.Combine(folder, "notes_later.json")),
            ["roomOnly"] = notes?["tracks"] is JsonArray tr && tr.Any(t => t?.GetValue<string>() == "room"),
            ["guessed"] = notes?["guessed_names"] is JsonArray g && g.Count > 0 ? g.DeepClone() : null,
            ["edited"] = File.Exists(Path.Combine(folder, "notes.original.json")),
            ["calendar"] = info?["calendar"] is JsonObject cal ? new JsonObject
            {
                ["id"] = cal["id"]?.DeepClone(), ["title"] = cal["title"]?.DeepClone(), ["seriesKey"] = cal["seriesKey"]?.DeepClone(),
                ["start"] = cal["start"]?.DeepClone(), ["attendees"] = cal["attendees"]?.DeepClone(),
            } : null,
        };
    }

    /// The meeting folders: the notes folder's, and the recordings not processed yet (Paths.Recordings).
    static IEnumerable<string> Folders(string root) =>
        new[] { Paths.Recordings, root }.Where(Directory.Exists).SelectMany(Directory.EnumerateDirectories);

    public static JsonArray List(string root)
    {
        var items = Folders(root).Select(Summary).OfType<JsonObject>()
            .Where(m => !(m["notepad"]!.GetValue<bool>() && !m["hasNotes"]!.GetValue<bool>() && !m["hasTyped"]!.GetValue<bool>()))  // an empty notepad
            .OrderByDescending(m => m["date"]!.GetValue<string>(), StringComparer.Ordinal);
        return new JsonArray(items.ToArray<JsonNode>());
    }

    /// The name in meeting.json (the calendar's, or typed): the engine keeps it for the notes.
    public static string InfoTitle(string folder) => Read(folder, "meeting.json")?["title"]?.GetValue<string>()?.Trim() ?? "";

    /// The meeting's name as the list shows it.
    public static string TitleOf(string folder) => Title(Read(folder, "meeting.json"), Read(folder, "notes.json"));

    /// What was decided last time (else the summary), for the brief before the next one.
    public static JsonArray Highlights(string folder, int count = 5)
    {
        var notes = Read(folder, "notes.json");
        var items = notes?["decisions"] is JsonArray d && d.Count > 0 ? d : notes?["summary"] as JsonArray ?? [];
        return new JsonArray(items.Take(count).Select(i => i?.DeepClone()).ToArray());
    }

    /// Everything a meeting window shows: the list entry, the notes and the transcript's lines.
    public static JsonObject? Detail(string root, string id)
    {
        var folder = FolderOf(root, id);
        if (folder == null || Summary(folder) is not { } m) return null;
        m["notes"] = Read(folder, "notes.json");
        m["folder"] = folder;
        if (m["notepad"]!.GetValue<bool>())  // the notepad's own text and name, as typed
        {
            m["typed"] = Typed(Read(folder, "meeting.json"));
            m["padTitle"] = InfoTitle(folder);
        }
        var lines = new JsonArray();
        if (Read(folder, "transcript.json")?["utterances"] is JsonArray utts)
            foreach (var u in utts)
                lines.Add(new JsonObject
                {
                    ["start"] = u?["start"]?.GetValue<double>() ?? 0,
                    ["end"] = u?["end"]?.GetValue<double>() ?? 0,  // talk time
                    ["speaker"] = u?["speaker"]?.GetValue<string>() ?? "",
                    ["text"] = u?["text"]?.GetValue<string>() ?? "",
                });
        m["transcript"] = lines;
        return m;
    }

    /// Notepads opened and closed without a word typed (only their meeting.json): at the start, when
    /// no notepad is open, their folders go.
    public static void DropEmptyNotepads(string root)
    {
        if (!Directory.Exists(root)) return;
        foreach (var folder in Directory.EnumerateDirectories(root))
            try
            {
                var entries = Directory.GetFileSystemEntries(folder);
                if (entries.Length != 1 || Path.GetFileName(entries[0]) != "meeting.json") continue;
                var info = Read(folder, "meeting.json");
                if (IsNotepad(info, null) && Typed(info).Trim().Length == 0) Directory.Delete(folder, true);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// The meeting's folder, only if it really is one of the notes folder or of the recordings not
    /// processed yet (ids come from the page).
    public static string? FolderOf(string root, string id)
    {
        if (id.Length == 0 || id.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || id is "." or "..") return null;
        return new[] { Path.Combine(Paths.Recordings, id), Path.Combine(root, id) }.FirstOrDefault(Directory.Exists);
    }

    public static void SetDone(string folder, int index, bool done)
    {
        var set = Done(folder).ToHashSet();
        if (done) set.Add(index); else set.Remove(index);
        SetAllDone(folder, set);
    }

    /// The to-dos ticked off, all at once (after editing the list, the ticks follow their to-dos).
    public static void SetAllDone(string folder, IEnumerable<int> done) =>
        Paths.WriteWhole(Path.Combine(folder, "todo.json"), JsonSerializer.Serialize(done.Distinct().Order().ToList()));

    /// Sets one field of meeting.json (the template, the duration…), or several at once.
    public static void SetInfo(string folder, string key, JsonNode? value) => SetInfo(folder, (key, value));

    public static void SetInfo(string folder, params (string Key, JsonNode? Value)[] fields)
    {
        var info = Read(folder, "meeting.json") as JsonObject ?? [];
        foreach (var (key, value) in fields) info[key] = value;
        Paths.WriteWhole(Path.Combine(folder, "meeting.json"), info.ToJsonString());
    }

    /// Notes edited in the meeting window. The model's own notes are kept once, at the first edit
    /// (notes.original.json, as on the Mac); the engine then rewrites notes.md (hesper render).
    public static void SaveNotes(string folder, JsonObject edited)
    {
        var path = Path.Combine(folder, "notes.json");
        var original = Path.Combine(folder, "notes.original.json");
        if (File.Exists(path) && !File.Exists(original)) File.Copy(path, original);
        var notes = Read(folder, "notes.json") as JsonObject ?? [];
        foreach (var (k, v) in edited) notes[k] = v?.DeepClone();
        Paths.WriteWhole(path, notes.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
    }

    /// A possible to-do (one the check doubted): added at the end of the to-do list (the ticks keep their
    /// places), or dropped. The model's own notes are kept once, as for any edit (notes.original.json).
    public static void MovePossible(string folder, int index, bool accept)
    {
        if (Read(folder, "notes.json") is not JsonObject notes || notes["possible"] is not JsonArray possible || index >= possible.Count) return;
        var path = Path.Combine(folder, "notes.json");
        var original = Path.Combine(folder, "notes.original.json");
        if (!File.Exists(original)) File.Copy(path, original);
        var item = possible[index]!.DeepClone();
        possible.RemoveAt(index);
        if (accept)
        {
            if (notes["actions"] is not JsonArray actions) notes["actions"] = actions = new JsonArray();
            actions.Add(item);
        }
        Paths.WriteWhole(path, notes.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
    }

    /// Removes one to-do; the ticks of the ones after it move up with them.
    public static void DeleteTodo(string folder, int index)
    {
        if (Read(folder, "notes.json") is not JsonObject notes || notes["actions"] is not JsonArray actions || index >= actions.Count) return;
        var path = Path.Combine(folder, "notes.json");
        var original = Path.Combine(folder, "notes.original.json");
        if (!File.Exists(original)) File.Copy(path, original);
        actions.RemoveAt(index);
        Paths.WriteWhole(path, notes.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
        var done = Done(folder).Where(i => i != index).Select(i => i > index ? i - 1 : i).ToList();
        Paths.WriteWhole(Path.Combine(folder, "todo.json"), JsonSerializer.Serialize(done));
    }

    /// The names guessed from the calendar, still to be confirmed.
    public static List<string> GuessedNames(string folder) =>
        (Read(folder, "notes.json")?["guessed_names"] as JsonArray ?? []).Select(n => n?.GetValue<string>() ?? "").Where(n => n.Length > 0).ToList();

    /// The meetings whose title, notes or transcript contain every word.
    public static JsonArray Search(string root, string query)
    {
        var words = query.ToLowerInvariant().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var hits = new JsonArray();
        if (words.Length == 0) return hits;
        foreach (var folder in Folders(root))
        {
            var text = string.Join("\n", new[] { "meeting.json", "notes.json", "transcript.md" }
                .Select(f => Path.Combine(folder, f)).Where(File.Exists).Select(File.ReadAllText)).ToLowerInvariant();
            if (words.All(text.Contains)) hits.Add(Path.GetFileName(folder));
        }
        return hits;
    }

    /// Short voice samples per speaker (clips.json and clips\*.wav, made by the engine): {speaker:
    /// [{file, start, text}]}, or null when the meeting has none (yet).
    public static JsonObject? Clips(string folder) => Read(folder, "clips.json") as JsonObject;

    /// One voice sample's file, only if it really is in that meeting's clips folder (names come from the page).
    public static string? ClipFile(string root, string id, string name)
    {
        if (FolderOf(root, id) is not { } folder || name.Length == 0 || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0) return null;
        var path = Path.Combine(folder, "clips", name);
        return File.Exists(path) ? path : null;
    }

    /// The first things each speaker said (to tell who is who when naming them).
    public static JsonObject Samples(string folder, int perSpeaker = 3)
    {
        var outp = new JsonObject();
        if (Read(folder, "transcript.json")?["utterances"] is not JsonArray utts) return outp;
        foreach (var u in utts)
        {
            var spk = u?["speaker"]?.GetValue<string>();
            var text = u?["text"]?.GetValue<string>() ?? "";
            if (spk == null || text.Split(' ').Length < 4) continue;
            var list = outp[spk] as JsonArray ?? (JsonArray)(outp[spk] = new JsonArray());
            if (list.Count < perSpeaker) list.Add(text.Length > 140 ? text[..140] + "…" : text);
        }
        return outp;
    }
}
