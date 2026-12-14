#!/usr/bin/env bash
# Get ACE-Step 1.5 ready on a CPU runner (extra memory + lifted time limit).   usage: engine/ace_setup.sh
set -e
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /opt/hostedtoolcache/CodeQL 2>/dev/null || true
# extra memory for the song model on a 16 GB machine
sudo swapoff -a || true; sudo fallocate -l 12G /mnt/swapfile && sudo chmod 600 /mnt/swapfile && sudo mkswap /mnt/swapfile >/dev/null && sudo swapon /mnt/swapfile; free -g
command -v ffmpeg >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg >/dev/null; }   # the song model exports mp3 through ffmpeg (not on the newest runner image)
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone -q --depth 1 https://github.com/ACE-Step/ACE-Step-1.5.git /tmp/ace
cd /tmp/ace && ~/.local/bin/uv sync -q 2>&1 | tail -3
# ACE-Step stops any song that takes longer than 600 s; on a CPU a long song needs much more - allow an hour
python3 - <<'PY'
import pathlib, re
for f in pathlib.Path("/tmp/ace/acestep").rglob("*.py"):
    t = f.read_text(encoding="utf-8", errors="ignore")
    if "timeout" not in t.lower():
        continue
    n = re.sub(r"(timeout\w*\s*[:=]\s*(?:float\s*=\s*|int\s*=\s*)?)(600(?:\.0)?)\b", r"\g<1>3600", t, flags=re.I)
    n = re.sub(r"(getenv\([^)]*TIMEOUT[^)]*,\s*[\"']?)600([\"']?\))", r"\g<1>3600\2", n, flags=re.I)
    if n != t:
        f.write_text(n, encoding="utf-8"); print("raised generation timeout in", f)
PY
