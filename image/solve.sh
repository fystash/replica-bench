#!/bin/bash
# Oracle: the perfect clone is the reference itself.
#
# Harbor requires a solution that scores full marks, and this gives one for
# free while also proving the whole grading path end to end — if the oracle
# does not score 1.0, the task is broken, not the agent.
#
# The copy comes from /solution, which Harbor uploads only when the oracle
# agent runs. It deliberately does not read /opt/reference: the oracle runs as
# the same unprivileged user as a real agent, and if it could reach the hidden
# source, so could they.
set -euo pipefail

mkdir -p /workspace/clone
cp /solution/app.py /workspace/clone/app.py

cat > /workspace/clone/run.sh <<'EOF'
#!/bin/bash
exec python3 "$(dirname "$0")/app.py" --host 127.0.0.1 --port "${PORT:-3001}"
EOF
chmod 0755 /workspace/clone/run.sh

echo "oracle: copied reference into /workspace/clone"
