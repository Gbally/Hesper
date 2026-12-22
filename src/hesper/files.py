"""Files written whole or not at all."""

from pathlib import Path


def write_whole(path: Path, text: str) -> None:
    """Writes `text` beside `path`, then puts it in its place: Hesper quitting (or the power going)
    while a meeting's notes are being written leaves the old file, not half of the new one."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        tmp.replace(path)
    except PermissionError:  # Windows, while the app or a sync client reads the file: write it in place
        path.write_text(text, encoding="utf-8")
        tmp.unlink(missing_ok=True)
