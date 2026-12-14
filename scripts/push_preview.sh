#!/usr/bin/env bash
# usage: scripts/push_preview.sh <src_dir> <dest_dir_in_previews_branch> <message>     (needs GH_TOKEN, GITHUB_REPOSITORY)
set +e
git config --global user.name "polo-bot"; git config --global user.email "polo-bot@users.noreply.github.com"
rm -rf /tmp/pv; U="https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
git clone -q --depth 1 --branch previews "$U" /tmp/pv 2>/dev/null || { mkdir /tmp/pv && cd /tmp/pv && git init -q -b previews && git remote add origin "$U"; }
mkdir -p "/tmp/pv/$2" && cp -r "$1"/. "/tmp/pv/$2/"
cd /tmp/pv && git add -A && git commit -q -m "$3"
for i in 1 2 3 4; do git pull -q --rebase origin previews 2>/dev/null; git push -q origin HEAD:previews && break; sleep 5; done
exit 0
