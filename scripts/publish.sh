#!/bin/bash
# Push this directory to the public Replica Bench repository.
#
# The canonical source lives in fystash-infra; this mirrors it out rather than
# nesting a second git repo inside the monorepo checkout.
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE="${REMOTE:-https://github.com/fystash/replica-bench.git}"
MESSAGE="${1:-Sync Replica Bench from fystash-infra}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

rsync -a --delete \
    --exclude '.venv' --exclude 'dist' --exclude 'jobs' \
    --exclude '__pycache__' --exclude '.git' \
    "$SRC/" "$WORK/"

cd "$WORK"
git init -q -b main
git add -A
author_name=${GIT_NAME:-Clayton DCruze}
author_email=${GIT_EMAIL:-fyestash@gmail.com}
git -c "user.name=$author_name" -c "user.email=$author_email" \
    commit -q -m "$MESSAGE"
git remote add origin "$REMOTE"
git push -f -q origin main

echo "pushed $(git rev-parse --short HEAD) to $REMOTE"
