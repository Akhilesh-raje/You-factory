"""The doctor: a free AI model (Gemini, same keys as the factory) that looks at a FAILED factory run,
works out why, and does something about it.

  python factory/doctor.py <failed_run_id> [--no-retry]

  transient  (network blip, server 5xx, runner hiccup)  -> re-runs the factory once
  quota      (free AI / YouTube daily limit used up)     -> notes it; the next scheduled run retries
  needs_user (expired/revoked token, missing secret,     -> opens an issue telling you exactly what to do
              account setting only you can change)
  bug        (a real mistake in the code)                -> writes a fix, checks it at least compiles,
                                                            puts it on a branch + pull request; merged
                                                            and re-run automatically only if the repo
                                                            variable AUTO_MERGE_FIXES is "true"

Every decision is logged in factory/state/doctor.json and the run's summary.
"""
import json, os, pathlib, re, subprocess, sys, time
from common import FACTORY, ROOT, llm_json, log

REPO = os.environ.get("GITHUB_REPOSITORY", "")
CODE_EXT = (".py", ".mjs", ".ts", ".tsx", ".yml", ".json", ".sh")
NOISE = re.compile(r"GEMINI_API_KEY|OPENROUTER|TOKEN_JSON|IG_ACCESS|IG_USER|GH_TOKEN|pythonLocation|PKG_CONFIG|_ROOT_DIR|"
                   r"LD_LIBRARY|##\[group\]|##\[endgroup\]|^\s*env:\s*$|Download action repository|hint:")


def sh(*a, check=True):
    return subprocess.run(a, capture_output=True, text=True, check=check, cwd=ROOT)


def failure_log(run_id, max_lines=350):
    out = sh("gh", "run", "view", str(run_id), "--log-failed", "-R", REPO, check=False).stdout
    lines = [re.sub(r"^\S+\t[^\t]*\t\S+Z ", "", l) for l in out.splitlines()]  # drop "job<TAB>step<TAB>timestamp"
    lines = [l for l in lines if l.strip() and not NOISE.search(l)]
    return "\n".join(lines[-max_lines:])


def failed_step(run_id):
    j = json.loads(sh("gh", "run", "view", str(run_id), "--json", "jobs", "-R", REPO).stdout)
    for job in j["jobs"]:
        for s in job["steps"]:
            if s.get("conclusion") == "failure":
                return s["name"]
    return "unknown"


def code_files():
    files = sh("git", "ls-files").stdout.split()
    return [f for f in files if f.endswith(CODE_EXT) and not f.startswith(("episode/", "factory/state/", "src/timeline",
                                                                          "src/vshorts", "src/shorts", "src/mapviews"))]


def diagnose(step, logtext, files):
    return llm_json(f"""You are the on-call engineer for an automated YouTube/Instagram video factory that runs as a
GitHub Actions workflow (Python + Node/Remotion + ffmpeg, free Gemini models for writing, YouTube Data API,
Instagram Graph API, Google Drive API). A run just FAILED.

FAILED STEP: {step}
LAST LINES OF THE FAILED STEP'S LOG:
{logtext}

REPO FILES: {json.dumps(files)}

Classify the root cause - be strict, guessing "bug" when it's really a flaky network call wastes a fix:
- "transient": network error, timeout, HTTP 5xx, a runner/infrastructure hiccup, a one-off bad answer from the AI
- "quota": a free daily limit used up (Gemini 429 per-day, YouTube quotaExceeded, Instagram rate limit)
- "needs_user": something only the account owner can fix (expired/revoked/invalid token, missing secret,
  permission not granted, channel/app setting, account verification)
- "bug": the code itself is wrong and will fail the same way next time
JSON: {{"kind":"transient|quota|needs_user|bug","summary":"1-2 plain sentences a non-programmer understands",
"user_action":"only for needs_user: exact steps for the owner","files":["up to 3 repo files to read to fix a bug"]}}""",
                    temperature=0.1)


def propose_fix(step, logtext, diag, files):
    blobs = []
    for f in files[:3]:
        p = ROOT / f
        if p.exists():
            blobs.append(f"===== {f} =====\n{p.read_text(encoding='utf-8', errors='replace')[:60000]}")
    return llm_json(f"""A GitHub Actions run of a video factory failed. Fix the bug with the SMALLEST possible change.

FAILED STEP: {step}
DIAGNOSIS: {diag.get('summary')}
LOG (last lines):
{logtext[-12000:]}

FILES:
{chr(10).join(blobs)}

Rules: change as little as possible; don't refactor; don't remove safety checks or quality gates to make an error
disappear; don't touch secrets. Each edit replaces an EXACT substring that appears ONCE in that file (copy it
character for character, including indentation) with new text.
JSON: {{"title":"short PR title","explanation":"what was wrong and why this fixes it, 2-4 sentences",
"edits":[{{"file":"path","old":"exact existing text","new":"replacement text"}}]}}""", temperature=0.1, max_tokens=16000)


def apply_edits(edits):
    changed = []
    for e in edits:
        f, old, new = e.get("file", ""), e.get("old", ""), e.get("new", "")
        p = ROOT / f
        if not (f and old and p.exists() and f in code_files()) or f.startswith(".github/"):  # workflows: human-only
            raise ValueError(f"bad edit target {f!r}")
        text = p.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ValueError(f"'old' text found {text.count(old)}x in {f} (must be exactly once)")
        p.write_text(text.replace(old, new), encoding="utf-8")
        changed.append(f)
    return sorted(set(changed))


def still_valid(files):
    """Cheap safety net before anything is pushed: the changed files must at least parse."""
    for f in files:
        if f.endswith(".py"):
            r = sh(sys.executable, "-m", "py_compile", f, check=False)
        elif f.endswith(".mjs"):
            r = sh("node", "--check", f, check=False)
        elif f.endswith(".json"):
            try:
                json.loads((ROOT / f).read_text(encoding="utf-8")); continue
            except ValueError as e:
                return f"{f}: {e}"
        elif f.endswith(".yml"):
            r = sh(sys.executable, "-c", f"import yaml;yaml.safe_load(open('{f}'))", check=False)
            if r.returncode and "No module named" in r.stderr:
                continue
        else:
            continue
        if r.returncode:
            return f"{f}: {(r.stderr or r.stdout)[-400:]}"
    return None


def issue(title, body):
    r = sh("gh", "issue", "create", "-R", REPO, "--title", title, "--body", body, check=False)
    log(f"issue: {r.stdout.strip() or r.stderr.strip()[:200]}")


RUN_CHANNEL = "main"  # set in main(): which channel the failed run belonged to
IS_FILL = False       # the failed run was a buffer fill: its retry must be a fill too (a plain retry would PUBLISH a video at once)


def rerun():
    extra = ["-f", "fill=1"] if IS_FILL else []
    r = sh("gh", "workflow", "run", "daily-factory.yml", "-R", REPO, "-f", "retry=1", *extra, "-f", f"channel={RUN_CHANNEL}", check=False)
    log("re-run requested" if r.returncode == 0 else f"re-run failed: {r.stderr[:200]}")


def record(entry):
    f = FACTORY / "state" / "doctor.json"
    hist = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    f.write_text(json.dumps((hist + [entry])[-100:], ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as s:
            s.write(f"## Doctor: {entry['kind']}\n{entry['summary']}\n\n{entry.get('action', '')}\n")


def main(run_id, may_retry=True):
    global RUN_CHANNEL, IS_FILL
    try:  # the failing run calls the doctor itself AND GitHub may fire workflow_run: handle each run once
        hist = json.loads((FACTORY / "state" / "doctor.json").read_text(encoding="utf-8"))
        if any(str(h.get("run")) == str(run_id) for h in hist):
            log(f"run {run_id} was already handled - nothing to do"); return
    except Exception:  # noqa: BLE001
        pass
    try:  # the run's title ends in "[channel]" (untagged = main)
        t = json.loads(sh("gh", "run", "view", str(run_id), "--json", "displayTitle", "-R", REPO).stdout)["displayTitle"]
        m = re.search(r"\[([\w-]+)\]\s*$", t)
        RUN_CHANNEL = m.group(1) if m else "main"
        IS_FILL = t.startswith("buffer fill")
    except Exception:  # noqa: BLE001
        RUN_CHANNEL = "main"
    url = f"https://github.com/{REPO}/actions/runs/{run_id}"
    step = failed_step(run_id)
    logtext = failure_log(run_id)
    files = code_files()
    try:
        diag = diagnose(step, logtext, files)
    except Exception as e:  # noqa: BLE001  the AI itself is unavailable (e.g. out of quota): still report + retry once
        diag = {"kind": "unknown", "summary": f"The doctor's AI was unavailable ({str(e)[:150]}), so this wasn't diagnosed."}
    diag = diag if isinstance(diag, dict) else {}
    kind = diag.get("kind", "unknown")
    summary = diag.get("summary", "(no summary)")
    log(f"{kind}: {summary}")
    entry = {"run": run_id, "date": time.strftime("%Y-%m-%d %H:%M"), "step": step, "kind": kind, "summary": summary}

    if kind == "transient":
        if may_retry:
            rerun(); entry["action"] = "re-ran the factory once"
        else:
            entry["action"] = "already a retry - waiting for the next scheduled run"
            issue(f"Factory failed twice: {step}", f"{summary}\n\nRun: {url}\nThe doctor's retry failed too; the next scheduled run will try again.")
    elif kind == "unknown":
        if may_retry:
            rerun()
        issue(f"Factory failed: {step}", f"{summary}\n\nRun: {url}\n\nLast log lines:\n```\n{logtext[-3000:]}\n```")
        entry["action"] = "opened an issue" + (" and re-ran once" if may_retry else "")
    elif kind == "quota":
        entry["action"] = "free daily limit - the next scheduled run retries (limits reset at midnight Pacific)"
    elif kind == "needs_user":
        entry["action"] = "opened an issue for you"
        issue(f"Action needed: {step}", f"**What happened:** {summary}\n\n**What to do:** {diag.get('user_action', 'see the run log')}\n\nRun: {url}")
    else:  # bug
        try:
            fix = propose_fix(step, logtext, diag, [f for f in diag.get("files", []) if f in files])
            changed = apply_edits(fix.get("edits", []))
            bad = still_valid(changed)
            if bad:
                raise ValueError(f"the proposed fix doesn't even parse: {bad}")
            branch = f"doctor/run-{run_id}"
            sh("git", "config", "user.name", "factory-doctor"); sh("git", "config", "user.email", "factory-doctor@users.noreply.github.com")
            sh("git", "checkout", "-b", branch); sh("git", "add", *changed)
            sh("git", "commit", "-m", f"doctor: {fix.get('title', 'fix')}\n\n{fix.get('explanation', '')}\n\nFailed run: {url}")
            sh("git", "push", "-u", "origin", branch)
            body = (f"**Why the run failed:** {summary}\n\n**The fix:** {fix.get('explanation', '')}\n\nFailed run: {url}\n\n"
                    "_Written by the factory's AI doctor. Read the diff before merging._")
            pr = sh("gh", "pr", "create", "-R", REPO, "--head", branch, "--title", f"doctor: {fix.get('title', 'fix')}", "--body", body, check=False)
            if pr.returncode:  # repos block Actions from opening PRs by default
                issue(f"Doctor has a fix: {fix.get('title', '')}",
                      body + f"\n\nThe fix is on branch `{branch}` (GitHub blocked opening a pull request automatically: "
                             "Settings > Actions > General > 'Allow GitHub Actions to create and approve pull requests').")
                entry["action"] = f"fix pushed to branch {branch}, issue opened"
            else:
                entry["action"] = f"pull request: {pr.stdout.strip()}"
                if os.environ.get("AUTO_MERGE_FIXES") == "true" and may_retry:
                    m = sh("gh", "pr", "merge", pr.stdout.strip(), "--squash", "--delete-branch", "-R", REPO, check=False)
                    if m.returncode == 0:
                        rerun(); entry["action"] += " - auto-merged and re-ran"
                    else:
                        entry["action"] += f" - auto-merge failed: {m.stderr[:150]}"
        except Exception as e:  # noqa: BLE001  no usable fix: still tell the owner what broke
            entry["action"] = f"couldn't produce a safe fix ({str(e)[:200]}); opened an issue"
            issue(f"Factory bug: {step}", f"{summary}\n\nRun: {url}\n\nThe doctor couldn't write a safe fix automatically: {str(e)[:300]}")
            sh("git", "checkout", "--", ".", check=False)
    log(entry["action"])
    record(entry)


if __name__ == "__main__":
    main(sys.argv[1], may_retry="--no-retry" not in sys.argv)
