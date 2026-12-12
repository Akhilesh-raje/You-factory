"""
Once a day: a short health report for every channel, posted as a comment on the "Daily report"
issue (GitHub e-mails you and shows it in the GitHub mobile app).

  python scripts/daily_report.py          (from engage.yml on the main channel; skips if already sent today)

Per channel, last 24 h: videos made / failed, what the doctor did, YouTube subscribers + views
(main channel, where the token is available in this run), and anything that needs you.
"""
import datetime as dt, json, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))
sys.path.insert(0, str(ROOT / "scripts"))
from common import STATE, log  # noqa: E402

MARK = STATE / "daily_report.json"


def gh(*a):
    return subprocess.run(["gh", *a], capture_output=True, text=True)


def runs(workflow, since):
    r = gh("run", "list", "-w", workflow, "-L", "60", "--created", f">={since}",
           "--json", "displayTitle,conclusion,status,createdAt,databaseId")
    return json.loads(r.stdout or "[]")


def chan(title):
    m = re.search(r"\[([\w-]+)\]\s*$", title or "")
    return m.group(1) if m else "main"


def main():
    today = dt.date.today().isoformat()
    sent = json.loads(MARK.read_text()) if MARK.exists() else {}
    if sent.get("day") == today:
        log("daily report already sent today"); return
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fac = runs("daily-factory.yml", since)
    doc = runs("doctor.yml", since)
    lines = [f"### Daily report - {today}", ""]

    try:  # main channel numbers
        from upload_youtube import youtube
        st = youtube().channels().list(part="statistics,snippet", mine=True).execute()["items"][0]
        s = st["statistics"]
        lines += [f"**{st['snippet']['title']}**: {int(s.get('subscriberCount', 0)):,} subscribers, "
                  f"{int(s.get('viewCount', 0)):,} total views, {s.get('videoCount', '?')} videos", ""]
    except (Exception, SystemExit) as e:  # noqa: BLE001
        lines += [f"(YouTube numbers unavailable: {str(e)[:120]})", ""]

    for ch in sorted({chan(r["displayTitle"]) for r in fac} | {"main"}):
        mine = [r for r in fac if chan(r["displayTitle"]) == ch and r["status"] == "completed"]
        made = []
        for r in mine:
            if r["conclusion"] != "success":
                continue
            j = gh("api", f"repos/{{owner}}/{{repo}}/actions/runs/{r['databaseId']}/jobs",
                   "--jq", '[.jobs[].steps[]? | select(.name=="6 Upload to YouTube" and .conclusion=="success")] | length')
            if j.stdout.strip() not in ("", "0"):
                made.append(r)
        failed = [r for r in mine if r["conclusion"] == "failure"]
        lines.append(f"**[{ch}]** videos published: {len(made)} · failed runs: {len(failed)}")
    if doc:
        lines.append(f"Doctor: stepped in {len([d for d in doc if d['conclusion'] == 'success'])} time(s).")
    lessons = STATE / "learnings.json"
    if lessons.exists():
        l = json.loads(lessons.read_text()).get("lessons", "")
        if l:
            lines += ["", "**What the data says so far:**", l[:800]]
    issues = gh("issue", "list", "--state", "open", "--json", "title", "--jq", '[.[] | select((.title | startswith("Share kit") | not) and .title != "Daily report") | .title] | .[:5] | join("; ")').stdout.strip()
    if issues:
        lines += ["", f"**Open items that may need you:** {issues}"]
    body = "\n".join(lines)

    num = gh("issue", "list", "--state", "open", "--search", "Daily report in:title", "--json", "number,title",
             "--jq", '[.[] | select(.title == "Daily report")][0].number // empty').stdout.strip()
    if not num:
        r = gh("issue", "create", "--title", "Daily report", "--body",
               "One comment a day with how every channel is doing. Subscribe to this issue to get them by e-mail / in the GitHub app.")
        num = r.stdout.strip().rsplit("/", 1)[-1]
    r = gh("issue", "comment", num, "--body", body)
    log(f"daily report: {r.stdout.strip() or r.stderr.strip()[:200]}")
    if r.returncode == 0:
        MARK.parent.mkdir(parents=True, exist_ok=True)
        MARK.write_text(json.dumps({"day": today}))


if __name__ == "__main__":
    main()
