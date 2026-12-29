set -euo pipefail
source "$HOME/lab_runs/B07-08/out/env.sh"
mode="$1"
if pgrep -a qemu-system | grep -F "$W/"; then echo "B07-08 is running" >&2; exit 1; fi
"$PY" out/mkinitrd.py "$R" "$K/modules" "$W/boot.cpio.gz" out/guest
isolate_lab "$PY" out/runvm.py "$mode" "$K/vmlinuz-6.1.0-50-armmp" "$W/boot.cpio.gz" "$O/$mode"
