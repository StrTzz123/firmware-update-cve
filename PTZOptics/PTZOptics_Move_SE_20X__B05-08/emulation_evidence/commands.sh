#!/usr/bin/env bash
# On the client, for a repeat run:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-08/out/commands.sh'
# Add --history to include both unsuccessful generic-kernel runs as well.
# The original O was $HOME/lab_runs/B05-08/out. Replays keep the evidence separate.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-08"
export B="$PWD" W="$PWD/_work"
S="$B/out"
export O="$S/replay-$(date +%Y%m%d-%H%M%S)-$$"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1
ulimit -c 0
umask 077
case "${1:-}" in ''|--history) ;; *) echo 'Usage: commands.sh [--history]' >&2; exit 2;; esac
live_vm() { pgrep -a qemu-system | grep -F 'B05-08'; }
if live_vm; then exit 1; fi
mkdir "$O"
mkdir "$W"  # Refuse to touch an existing work tree.
cleanup_run() {
    if live_vm > "$O/remaining-vms.txt"; then
        echo "B05-08 still running. Keeping its work tree." >&2
        return 1
    fi
    rm -rf -- "$B/_work"
    sha256sum sample.fw > "$O/sha256.after"
    sha256sum -c "$O/sha256.before" > "$O/integrity.txt"
}
trap cleanup_run EXIT
mkdir "$W"/{tmp,cache,config,run}
echo "Output directory $O"
sha256sum sample.fw > "$O/sha256.before"
sha256sum -c "$S/sha256.before"
cat emu_boot_probe.py > /dev/null
7z x -o_work/pkg sample.fw >"$O/unpack.log" 2>&1
binwalk _work/pkg/{dev/{RECOVER,rootfs*},userdata/*} >"$O/binwalk.log" 2>&1
7z x -o_work/upgrade _work/pkg/userdata/upgrade.img >>"$O/unpack.log" 2>&1
bash "$S/extract.sh" >"$O/ext4.log" 2>&1
bash "$S/layout.sh" >"$O/layout.txt" 2>&1
bash "$S/notes.sh"
# first_probe.sh runs from ~/IotAgentQemu and writes boot.log, boot.exit and boot.json.
# Original additional check during this boot (PID and port captured in first-qemu.txt):
# curl -q --noproxy '*' -sv --max-time 6 -i http://127.0.0.1:55963/ -H 'Host: 192.168.0.1' >out/first-http.txt 2>out/first-http.stderr
bash "$S/first_probe.sh"
if live_vm; then exit 1; fi
cp "$S/init" "$S/watch.sh" "$O/"
bash "$S/build.sh" > "$O/build.log" 2>&1
bash "$S/vendor.sh"
if [ "${1:-}" = --history ]; then
    python "$S/run_vm.py" cold
    python "$S/run_vm.py" full
fi
python "$S/run_vm.py" web
for f in console.log dmesg.log netstat.txt probes.txt probes.stderr https.txt https.stderr host-ss.txt result.json; do
    if [ -f "$O/web/$f" ]; then cp "$O/web/$f" "$O/$f"; fi
done
python "$S/verify.py" | tee "$O/verification.txt"
