"""One-off: redraw the thumbnail, Short covers, carousel and story of videos already waiting in the
backup buffer (the videos themselves are untouched).   CHANNEL=bharat python factory/repair_buffer.py"""
import json, pathlib, re, shutil, subprocess, sys, tarfile, time, urllib.parse
from common import CHANNEL, ROOT, STATE, commons_info, http, log, slug


def gh(*a):
    return subprocess.run(["gh", *a], check=True, capture_output=True, text=True).stdout


def photos(name):
    """Fetch the episode's photos again, from the file names in its credits list."""
    txt = (ROOT / "out" / f"{name}-youtube.txt").read_text(encoding="utf-8")
    files = re.findall(r"^- (.+?\.(?:jpe?g|png|tiff?)): ", txt, re.M | re.I)
    out = ROOT / "public" / "images" / name
    out.mkdir(parents=True, exist_ok=True)
    got = 0
    for m in commons_info(["File:" + f for f in files]).values():
        try:
            key = slug(re.sub(r"\.[a-z]+$", "", m["file"]), 28).rstrip("_")
            try:
                data = http(m["url"], raw=True, timeout=180, tries=3)
            except Exception:  # noqa: BLE001  same fallback as write_episode: the plain file path
                data = http("https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(m["file"]),
                            raw=True, timeout=180, tries=3)
            (out / f"{key}.jpg").write_bytes(data)
            time.sleep(2)
            got += 1
        except Exception as e:  # noqa: BLE001
            log(f"  ! photo {m['file']} failed: {str(e)[:150]}")
    log(f"{name}: {got}/{len(files)} photos")
    return got


tag = f"buffer-{CHANNEL}"
for asset in gh("release", "view", tag, "--json", "assets", "--jq", ".assets[].name").split():
    name = asset.removesuffix(".tar")
    try:
        gh("release", "download", tag, "-p", asset, "-D", "/tmp", "--clobber")
        with tarfile.open(f"/tmp/{asset}") as t:
            members = t.getnames()
            t.extractall(ROOT)
        if not photos(name):
            raise RuntimeError("no photos, left as it was")
        meta = json.loads((STATE / f"{name}.meta.json").read_text(encoding="utf-8"))
        img = ROOT / "public" / "images" / name
        want = img / f"{meta['thumbnail_photo']}.jpg"
        if not want.exists():  # that one photo would not download: use another from the same episode
            shutil.copy(sorted(img.glob("*.jpg"))[0], want)
        for script in ("thumbnail", "short_covers", "ig_assets"):
            subprocess.run([sys.executable, str(ROOT / "factory" / f"{script}.py"), name], check=True)
        fresh = {str(p.relative_to(ROOT)) for p in (ROOT / "out").glob(f"*{name}*")}
        with tarfile.open(f"/tmp/{asset}", "w") as t:
            for m in sorted(set(members) | fresh):
                if (ROOT / m).is_file():
                    t.add(ROOT / m, arcname=m)
        # the publish run may have taken it meanwhile: never put a taken video back
        if asset in gh("release", "view", tag, "--json", "assets", "--jq", ".assets[].name").split():
            gh("release", "upload", tag, f"/tmp/{asset}", "--clobber")
            log(f"repaired {name}")
    except Exception as e:  # noqa: BLE001
        log(f"! {name} not repaired: {e}")
    finally:
        pathlib.Path(f"/tmp/{asset}").unlink(missing_ok=True)
        for p in (ROOT / "out").glob(f"*{name}*.mp4"):
            p.unlink()
