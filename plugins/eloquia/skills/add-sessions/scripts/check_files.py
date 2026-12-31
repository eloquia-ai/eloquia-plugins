#!/usr/bin/env python3
"""Check transcript files before they are added to Eloquia. Reads only, and prints JSON.

Usage: python3 check_files.py PATH [PATH ...]     files or folders
"""
import datetime
import hashlib
import json
import pathlib
import re
import stat
import sys

MIN_CHARS, MAX_BYTES = 2_000, 64 * 1024   # what the app can fill into one call
FOLDER_SUFFIXES = {".vtt", ".txt"}
ARROW = re.compile(r"^\d{1,2}:\d{2}:\d{2}[.,]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[.,]\d{3}", re.M)
TEAMS = re.compile(r"^.{1,80}?\s{2,}\d{1,2}:\d{2}(?::\d{2})?\s*$", re.M)
DATE = re.compile(r"(20\d{2})[-_. ]?([01]\d)[-_. ]?([0-3]\d)")


def skip_row(path, problem):
    return {"file": pathlib.Path(path).name, "ok": False, "problem": problem}


def decode_text(data):
    """Decode UTF-8, trimming a cut-off character at the end of a size peek."""
    for trim in range(4):
        chunk = data if trim == 0 else data[:-trim]
        if not chunk and data:
            continue
        try:
            return chunk.decode("utf-8-sig")
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", data, 0, 1, "not a text transcript")


def fill_title_and_date(row, path):
    named = DATE.search(path.stem)
    row["date"], row["date_from"] = None, "unknown"
    if named:
        try:
            row["date"] = datetime.date(*map(int, named.groups())).isoformat()
            row["date_from"] = "file name"
        except ValueError:
            pass
    if row["date"] is None:
        row["date"] = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        row["date_from"] = "when the file was last changed"
    title = DATE.sub(" ", path.stem) if row["date_from"] == "file name" else path.stem
    row["title"] = " ".join(re.sub(r"[_-]+", " ", title).split()) or path.stem


def check(path):
    path = pathlib.Path(path)
    try:
        info = path.stat()
    except OSError:
        return skip_row(path, "not a text transcript")
    if not stat.S_ISREG(info.st_mode):
        return skip_row(path, "not a text transcript")

    size = info.st_size
    row = {"file": path.name, "bytes": size}
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
    except OSError:
        return {**row, "ok": False, "problem": "not a text transcript"}

    too_long = size > MAX_BYTES or len(data) > MAX_BYTES
    peek = data[:MAX_BYTES]
    try:
        text = decode_text(peek if too_long else data)
    except UnicodeDecodeError:
        return {**row, "ok": False, "problem": "not a text transcript"}
    if ARROW.search(text):
        row["format"] = "WebVTT"
    elif path.suffix.lower() == ".txt" and len(TEAMS.findall(text)) >= 2:
        row["format"] = "Teams text"
    else:
        return {**row, "ok": False, "problem": "not a WebVTT or Teams transcript"}

    fill_title_and_date(row, path)

    if too_long:
        return {**row, "ok": False, "problem": "longer than 64 KB"}
    row["ok"] = True
    if len(text) < MIN_CHARS:
        row["note"] = "under 2,000 characters: too short to send by reference"
    row["reference"] = f"sha256:{hashlib.sha256(data).hexdigest()}:{path.resolve()}"
    return row


def inside(path, folder):
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except (OSError, ValueError):
        return False


def gather_folder(folder):
    items = []
    for path in sorted(folder.iterdir(), key=lambda item: item.name):
        if path.name.startswith("."):
            continue
        if path.is_symlink() and not inside(path, folder):
            items.append(skip_row(path, "outside the folder"))
            continue
        if path.is_dir():
            continue
        if path.suffix.lower() not in FOLDER_SUFFIXES:
            items.append(skip_row(path, "not a WebVTT or Teams transcript"))
            continue
        items.append(path)
    return items


def report(args):
    files = []
    for arg in map(pathlib.Path, args):
        if not arg.exists():
            sys.exit(f"error: {arg.name} does not exist")
        files += gather_folder(arg) if arg.is_dir() else [arg]
    out, seen = [], {}
    for item in files:
        row = item if isinstance(item, dict) else check(item)
        digest = row.get("reference", "").split(":")[1:2]
        name = row["file"]
        if digest and digest[0] in seen:
            row = {**row, "ok": False, "problem": f"same contents as {seen[digest[0]]}"}
        elif digest:
            seen[digest[0]] = name
        out.append(row)
    return out


def main(args):
    if not args:
        sys.exit(__doc__)
    print(json.dumps(report(args), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
