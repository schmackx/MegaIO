#!/bin/sh
cd "$(dirname "$0")"
python3 -m pip install -q --user -r requirements.txt 2>/dev/null || true
exec python3 main.py
