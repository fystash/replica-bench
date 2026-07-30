#!/bin/bash
# Score a clone directory with the real verifier, without going through Harbor.
#
# Used to baseline hand-written clones (see fixtures/) on exactly the code path
# a graded run takes, so the numbers are comparable to an agent's.
#
# Usage: baseline_clone.sh <image> <clone-dir> [task-dir]
set -euo pipefail

IMAGE="${1:?usage: baseline_clone.sh <image> <clone-dir> [task-dir]}"
CLONE_DIR="${2:?usage: baseline_clone.sh <image> <clone-dir> [task-dir]}"
TASK_DIR="${3:-$(dirname "$0")/../dist/tasks/replica-bench__forum}"
NAME="${NAME:-replica-baseline}"
DOCKER="${DOCKER:-docker}"

cleanup() { $DOCKER rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

$DOCKER run -d --name "$NAME" --entrypoint sleep "$IMAGE" infinity >/dev/null

# Place the clone the way an agent would have left it.
$DOCKER exec -u root "$NAME" bash -c 'rm -rf /workspace/clone && mkdir -p /workspace/clone'
$DOCKER cp "$CLONE_DIR/." "$NAME:/workspace/clone/"
$DOCKER exec -u root "$NAME" bash -c 'chown -R agent:agent /workspace/clone && chmod +x /workspace/clone/run.sh'

$DOCKER cp "$TASK_DIR/tests/test.sh" "$NAME:/tmp/test.sh"
$DOCKER exec -u root "$NAME" bash -c 'bash /tmp/test.sh'

echo
echo "== reward =="
$DOCKER exec -u root "$NAME" bash -c 'cat /logs/verifier/reward.json'
