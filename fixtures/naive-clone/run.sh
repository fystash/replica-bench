#!/bin/bash
exec python3 "$(dirname "$0")/app.py" --host 127.0.0.1 --port "${PORT:-3001}"
