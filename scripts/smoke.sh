#!/bin/bash
# Exercise a task image the way Harbor does, without Harbor.
#
# Both Harbor's Docker environment and Fystash start the container with the
# command replaced by `sleep infinity`, run the agent as the image's default
# user, and run the oracle and verifier as root. This reproduces that, and
# checks the thing the benchmark depends on: the agent cannot read the answer.
set -euo pipefail

IMAGE="${1:-replica-bench-forum:dev}"
NAME="${2:-replica-smoke}"
DOCKER="${DOCKER:-docker}"
TASK_DIR="${TASK_DIR:-$(dirname "$0")/../dist/tasks/replica-bench__forum}"

cleanup() { $DOCKER rm -f "$NAME" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

echo "== starting container =="
$DOCKER run -d --name "$NAME" --entrypoint sleep "$IMAGE" infinity >/dev/null

echo "== agent-side checks =="
whoami_out=$($DOCKER exec "$NAME" bash -c 'whoami')
[ "$whoami_out" = "agent" ] || fail "agent exec runs as '$whoami_out', expected 'agent'"
ok "agent execs run as the non-root agent user"

if $DOCKER exec "$NAME" bash -c 'cat /opt/reference/app.py' >/dev/null 2>&1; then
    fail "the agent can read the reference source"
fi
ok "reference source is unreadable by the agent"

if $DOCKER exec "$NAME" bash -c 'cat /opt/spec/forum.py' >/dev/null 2>&1; then
    fail "the agent can read the behavioural spec"
fi
ok "behavioural spec is unreadable by the agent"

echo "== reference app comes up on the agent's first command =="
for _ in $(seq 1 40); do
    if $DOCKER exec "$NAME" bash -c 'curl -fsS -o /dev/null http://127.0.0.1:3000/'; then
        break
    fi
    sleep 1
done
$DOCKER exec "$NAME" bash -c 'curl -fsS -o /dev/null http://127.0.0.1:3000/' \
    || fail "reference app never came up on port 3000"
ok "reference app is serving on 127.0.0.1:3000"

$DOCKER exec "$NAME" bash -c 'curl -fsS http://127.0.0.1:3000/ | grep -q "data-testid=\"post-list\""' \
    || fail "reference app is not rendering the expected markup"
ok "reference app renders the post list"

echo "== oracle =="
# Harbor copies solution/ in as root and then runs solve.sh as the agent phase
# user, which this task leaves as the image default.
$DOCKER exec -u root "$NAME" bash -c 'mkdir -p /solution && chmod 0755 /solution'
$DOCKER cp "$TASK_DIR/solution/." "$NAME:/solution/"
$DOCKER exec -u root "$NAME" bash -c 'chmod -R a+rX /solution'
$DOCKER exec "$NAME" bash -c 'bash /solution/solve.sh'
ok "oracle placed a clone in /workspace/clone as the unprivileged agent user"

echo "== verifier =="
# Harbor runs the verifier as [verifier].user, which this task pins to root.
$DOCKER cp "$TASK_DIR/tests/test.sh" "$NAME:/tmp/test.sh"
$DOCKER exec -u root "$NAME" bash -c 'bash /tmp/test.sh'

reward=$($DOCKER exec -u root "$NAME" bash -c 'cat /logs/verifier/reward.json')
echo "$reward"
python3 - "$reward" <<'PY' || fail "oracle did not score 1.0"
import json, sys
data = json.loads(sys.argv[1])
assert data["reward"] == 1.0, data
assert data["reference_pass_rate"] == 1.0, data
PY
ok "oracle scores 1.0"

echo
echo "smoke passed"
