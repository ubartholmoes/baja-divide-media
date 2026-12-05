#!/usr/bin/env python3
"""Dropbox inbox for the Baja Divide media kit.

Ulrich uploads original photos (HEIC with time + GPS) / voice memos with the Dropbox app into ONE folder:
  /Radsport/_2027/02_Baja Divide/Media-Upload      (no subfolders; what to build comes from his chat message)
Nothing is moved or deleted in Dropbox. Files already used are remembered by their Dropbox file id in stories/inbox.json.

Claude lists the folder and creates download links with the Dropbox connector (list_folder, download_link),
saves the tool results as JSON, and uses this script for the rest:

  inbox.py pending LIST.json            -> new files (not yet used), oldest first, as JSON list
  inbox.py fetch LINKS.json DIR         -> download every download_url into DIR (single-use URLs, curl)
  inbox.py done KEY [KEY ...]           -> mark files as used (after posting); KEY = "id:..." and "NAME|SIZE" (both!)
  inbox.py skip ID [ID ...]             -> same as done, for files Ulrich does not want to use
  inbox.py reset ID [ID ...]            -> make files pending again
"""
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "stories", "inbox.json")
MEDIA = (".heic", ".jpg", ".jpeg", ".png", ".m4a", ".mp3", ".wav", ".aac", ".mov", ".mp4")


def load():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"used": {}}


def save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(s, open(STATE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def entries(path):
    d = json.load(open(path, encoding="utf-8"))
    return d.get("entries", d) if isinstance(d, dict) else d


cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "pending":
    used = load()["used"]
    out = []
    for e in entries(sys.argv[2]):
        if e.get("object_type", "file") != "file" or not e["name"].lower().endswith(MEDIA):
            continue
        fid = e.get("file_id") or e.get("id")
        size = (e.get("file") or {}).get("size") or e.get("size")
        base = re.sub(r" \(\d+\)(?=\.[^.]+$)", "", e["name"])   # Dropbox renames re-uploads "IMG_1 (1).heic"
        if fid in used or f'{e["name"]}|{size}' in used or f'{base}|{size}' in used:   # re-upload gets a new id
            continue
        out.append({"name": e["name"], "id": fid,
                    "modified": e.get("client_modified") or e.get("modified_time"),
                    "size": size})
    out.sort(key=lambda x: (x["modified"] or "", x["name"]))
    print(json.dumps(out, indent=1, ensure_ascii=False))
elif cmd == "fetch":
    os.makedirs(sys.argv[3], exist_ok=True)
    bad = 0
    for e in entries(sys.argv[2]):
        dst = os.path.join(sys.argv[3], e["name"])
        r = subprocess.run(["curl", "-s", "-o", dst, "-w", "%{http_code} %{size_download}", e["download_url"]],
                           capture_output=True, text=True)
        code, got = (r.stdout.split() + ["0", "0"])[:2]
        ok = code == "200" and (not e.get("size") or int(got) == int(e["size"]))
        bad += not ok
        print(("ok  " if ok else "FAIL"), e["name"], code, got, e.get("id"))
    if bad:
        sys.exit(f"{bad} download(s) failed – links are single-use: create new ones with download_link and retry. "
                 "If the proxy refuses *.dropboxusercontent.com, use the Mac fallback (device_stage_files).")
elif cmd in ("done", "skip", "reset"):
    # args: id:... or NAME|SIZE (pass both so a re-upload of the same file is recognised)
    s = load()
    for h in sys.argv[2:]:
        if cmd == "reset": s["used"].pop(h, None)
        else: s["used"][h] = cmd
    save(s)
    print(cmd, len(sys.argv) - 2, "file(s);", len(s["used"]), "used in total")
else:
    sys.exit(__doc__)
