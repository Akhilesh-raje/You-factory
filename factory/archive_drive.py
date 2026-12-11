"""Archive one episode to its own Google Drive folder, then prune heavy files from the runner.

Uses the SAME Google account as the YouTube uploader, but its own token (DRIVE_TOKEN_JSON,
scope drive.file = it can only see folders/files it created itself, nothing else in your
Drive) - Google won't allow youtube + drive.file in one consent request. No rclone needed.

Layout on Drive (your Gemini AI Pro 2 TB storage):
  Polo-Factory/
    2026-12-12  The Mali Empire's Gold/
      video/      <name>.mp4  <name>-4k.mp4
      shorts/     <name>-s1.mp4 ... -s4.mp4
      thumbnail/  <name>-thumbnail.jpg
      captions/   <name>.srt
      script/     episode json, meta, credits, youtube.txt, platforms-copy.md, uploaded.json

  python factory/archive_drive.py <name> [--prune]
"""
import datetime as dt, json, mimetypes, sys
from common import CFG, FACTORY, ROOT, log

sys.path.insert(0, str(ROOT / "scripts"))
BASE = CFG.get("drive_folder", "Polo-Factory")
FOLDER = "application/vnd.google-apps.folder"


def drive():
    from googleapiclient.discovery import build
    from upload_youtube import drive_creds
    return build("drive", "v3", credentials=drive_creds(), cache_discovery=False)


def folder(svc, name, parent=None):
    q = f"name = '{name.replace(chr(39), ' ')}' and mimeType = '{FOLDER}' and trashed = false"
    if parent:
        q += f" and '{parent}' in parents"
    hit = svc.files().list(q=q, fields="files(id)", spaces="drive").execute().get("files", [])
    if hit:
        return hit[0]["id"]
    body = {"name": name.replace("'", " "), "mimeType": FOLDER, **({"parents": [parent]} if parent else {})}
    return svc.files().create(body=body, fields="id").execute()["id"]


def put(svc, path, parent):
    from googleapiclient.http import MediaFileUpload
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    media = MediaFileUpload(str(path), mimetype=mime, resumable=path.stat().st_size > 5_000_000, chunksize=50 * 2**20)
    f = svc.files().create(body={"name": path.name, "parents": [parent]}, media_body=media, fields="id,size").execute()
    ok = int(f.get("size", -1)) == path.stat().st_size
    log(f"  drive {'ok' if ok else 'SIZE MISMATCH'}: {path.name}")
    return ok


def main(name, prune=False):
    out, st = ROOT / "out", FACTORY / "state"
    meta = json.loads((st / f"{name}.meta.json").read_text(encoding="utf-8")) if (st / f"{name}.meta.json").exists() else {}
    title = meta.get("title", name)[:80]
    groups = {
        "video": [out / f"{name}-final.mp4", out / f"{name}-4k-final.mp4"],
        "shorts": [out / f"vshort-{name}-s{i}-final.mp4" for i in (1, 2, 3, 4)],
        "thumbnail": [out / f"{name}-thumbnail.jpg"],
        "captions": [out / f"{name}-captions.srt"],
        "script": [ROOT / "episode" / f"{name}.json", st / f"{name}.meta.json", out / f"{name}-youtube.txt",
                   out / f"{name}-uploaded.json", out / f"{name}-manifest.json", ROOT / "public" / "images" / name / "credits.json",
                   *[ROOT / "episode" / "vshorts" / f"{name}-s{i}.json" for i in (1, 2, 3, 4)]],
    }
    svc = drive()
    root = folder(svc, BASE)
    ep = folder(svc, f"{dt.date.today().isoformat()}  {title}", root)
    done = {}
    for sub, files in groups.items():
        files = [f for f in files if f.exists()]
        if files:
            fid = folder(svc, sub, ep)
            for f in files:
                done[f.name] = put(svc, f, fid)
    (st / f"{name}.archive.json").write_text(json.dumps({"folder_id": ep, "files": done}, indent=2))
    log(f"Drive: https://drive.google.com/drive/folders/{ep}")
    if prune:  # free the runner/repo: only delete what Drive confirmed byte-for-byte
        for sub in ("video", "shorts"):
            for f in groups[sub]:
                if f.exists() and done.get(f.name):
                    f.unlink()
    if groups["video"][0].exists() and not done.get(groups["video"][0].name):
        sys.exit("Main video did not archive correctly")


if __name__ == "__main__":
    main(sys.argv[1], "--prune" in sys.argv)
