#!/usr/bin/env bash
set -euo pipefail
install -m 755 "$O/init${1:-}" "$W/extras/init"
install -m 755 "$O/observe${1:-}" "$W/extras/lab/observe"
python "$O/mkinit.py" | gzip -1 > "$W/initrd.gz"
