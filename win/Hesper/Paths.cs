using System.Text;

namespace Hesper;

/// Where Hesper keeps its things: everything in %LOCALAPPDATA%\Hesper (~/.local/share/Hesper on
/// Linux: the engine, Python, models, settings; the Microsoft Store version: its package's folder),
/// the meetings in the notes folder. HESPER_HOME moves the first (a test setup). Shared with the Linux
/// app (linux/Hesper).
static class Paths
{
    public static string Home { get; } = Environment.GetEnvironmentVariable("HESPER_HOME") ?? Platform.StoreHome
        ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Hesper");

    /// Pictures of invented meetings (scripts/store_screenshots.ps1): HESPER_DEMO=1 with a test
    /// HESPER_HOME. Hesper then counts as set up, without its engine.
    public static bool Demo { get; } = Environment.GetEnvironmentVariable("HESPER_DEMO") == "1"
                                       && Environment.GetEnvironmentVariable("HESPER_HOME") != null;

    public static string Engine => Path.Combine(Home, "engine");          // the Python engine's source (src/, pyproject.toml, uv.lock)
    public static string Venv => Path.Combine(Home, "venv");
    public static string Python => OperatingSystem.IsWindows() ? Path.Combine(Venv, "Scripts", "python.exe") : Path.Combine(Venv, "bin", "python");
    public static string Uv => Path.Combine(Home, "uv", OperatingSystem.IsWindows() ? "uv.exe" : "uv");
    public static string ConfigFile => Path.Combine(Home, "config.toml");
    public static string Log => Path.Combine(Home, "hesper.log");
    /// Recordings until they're processed, then they move to the notes folder: a synced one
    /// (OneDrive…) only ever gets finished meetings, never audio being written (as on the Mac).
    public static string Recordings => Path.Combine(Home, "recordings");

    /// Documents\MeetingNotes; %USERPROFILE%\MeetingNotes when Documents is synced by OneDrive
    /// (meetings stay on this PC unless the user picks a synced folder). Linux: the Documents folder's.
    public static string DefaultNotesFolder()
    {
        if (!OperatingSystem.IsWindows()) return Path.Combine(XdgDocuments(), "MeetingNotes");
        var docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
        var synced = docs.Contains("OneDrive", StringComparison.OrdinalIgnoreCase);
        var root = synced ? Environment.GetFolderPath(Environment.SpecialFolder.UserProfile) : docs;
        return Path.Combine(root, "MeetingNotes");
    }

    /// Linux: the Documents folder in the user's language (XDG_DOCUMENTS_DIR in user-dirs.dirs), else
    /// ~/Documents, else the home folder.
    static string XdgDocuments()
    {
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        var config = Environment.GetEnvironmentVariable("XDG_CONFIG_HOME") is { Length: > 0 } c ? c : Path.Combine(home, ".config");
        try
        {
            foreach (var line in File.ReadLines(Path.Combine(config, "user-dirs.dirs")))
                if (line.StartsWith("XDG_DOCUMENTS_DIR="))
                {
                    var dir = line["XDG_DOCUMENTS_DIR=".Length..].Trim().Trim('"').Replace("$HOME", home);
                    if (dir.Length > 0 && dir != home && Directory.Exists(dir)) return dir;
                }
        }
        catch (IOException) { }
        var docs = Path.Combine(home, "Documents");
        return Directory.Exists(docs) ? docs : home;
    }

    /// A new meeting folder, named as the engine names them (hesper.cli.new_session_dir).
    public static string NewSession(string notesFolder, DateTime when, string title = "")
    {
        var slug = System.Text.RegularExpressions.Regex.Replace(title, @"[^\w-]+", "-").Trim('-');
        var name = when.ToString("yyyy-MM-dd_HHmm") + (slug.Length > 0 ? "_" + slug[..Math.Min(50, slug.Length)] : "");
        var path = Path.Combine(notesFolder, name);
        for (var n = 2; Directory.Exists(path) && Directory.EnumerateFileSystemEntries(path).Any(); n++)
            path = Path.Combine(notesFolder, $"{name}-{n}");
        Directory.CreateDirectory(path);
        return path;
    }

    /// Writes a file whole or not at all: beside its place first, then into it. Hesper stopped (or the
    /// power gone) meanwhile leaves the old file, not half of the new one.
    public static void WriteWhole(string path, string text)
    {
        var tmp = path + ".tmp";
        using (var f = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None))
        {
            f.Write(new UTF8Encoding(false).GetBytes(text));
            f.Flush(true);  // on the disk before it takes the old one's place
        }
        for (var i = 0; i < 5; i++)
        {
            try { File.Move(tmp, path, overwrite: true); return; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Thread.Sleep(20); }  // being read: the engine, a sync client, an antivirus
        }
        File.WriteAllText(path, text);  // in place, as a last resort (it says why if it can't either)
        File.Delete(tmp);
    }

    /// Appends to hesper.log (kept under ~1 MB).
    public static void WriteLog(string message)
    {
        try
        {
            Directory.CreateDirectory(Home);
            if (File.Exists(Log) && new FileInfo(Log).Length > 1_000_000) File.Delete(Log);
            File.AppendAllText(Log, $"[{DateTime.Now:s}] {message}{Environment.NewLine}", Encoding.UTF8);
        }
        catch (IOException) { }
    }
}
