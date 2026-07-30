#!/bin/bash
# Harbor verifier entrypoint. Runs as root; the real work is in /opt/spec/verify.py.
set -u

mkdir -p /logs/verifier
# Overwrite anything the agent may have left behind, on every path.
rm -f /logs/verifier/reward.json
echo 0 > /logs/verifier/reward.txt

python3 /opt/spec/verify.py --spec "{{SPEC}}"

# The reward file is the verdict, not this exit code.
exit 0
