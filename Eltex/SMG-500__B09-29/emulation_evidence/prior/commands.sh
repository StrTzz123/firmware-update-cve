#!/usr/bin/env bash
# On the Tsinghua Linux host. Reruns go to a fresh out/replay-... directory.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-29"
set -e
umask 077
export LC_ALL=C TZ=UTC PYTHONDONTWRITEBYTECODE=1
export B=$PWD W=$PWD/_work O=$PWD/out
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config
S=$B/out
test -f "$B/sample.fw"
sha256sum -c "$S/sample.sha256"
mkdir "$W" || { echo 'Existing _work preserved. Another run may be in progress.' >&2; exit 1; }
trap 'rm -rf -- "$B/_work"' EXIT
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
export O
O=$(mktemp -d "$S/replay-XXXXXXXX")
echo "Logs in $O"
bash "$S/extract.sh"
bash "$S/layout-extra.sh"
bash "$S/probe.sh"
# Recreate the three comparison runs in sequence (no port forwarding).
for trial in baseline no-board no-pcm; do
  bash "$S/$trial.sh" 2>"$O/$trial-command.log"
done
bash "$S/disk.sh" >"$O/disk.log" 2>&1
function run_observed_guest() {
  local trial=$1
  cp "$S/$trial-init" "$W/$trial-init"
  bash "$S/mkram.sh" "$W/$trial-init" > "$O/$trial-mkram.log" 2>&1
  python "$S/$trial.py" "$trial" > "$O/$trial-timeline.log" 2>&1
  cat "$O/$trial-timeline.log"
  if [ -f "$W/nic-headers.pcap" ]; then
    tcpdump -tttt -nn -e -r "$W/nic-headers.pcap" >"$O/$trial/nic-headers.txt" 2>&1
    tcpdump -tttt -nn -xx -r "$W/nic-headers.pcap" 'icmp' >"$O/$trial/icmp.txt" 2>&1
    rm "$W/nic-headers.pcap"
  fi
}
run_observed_guest emmc
run_observed_guest observed
run_observed_guest localweb
python "$S/summarize.py"
sha256sum -c "$O/sample.sha256" | tee "$O/sample-check.txt"
pgrep -a qemu-system | awk '{print substr($0,1,60)}' >"$O/qemu-after.txt" || :
if pgrep -a qemu-system | grep -F 'B09-29-'; then
  echo 'Unexpected matching QEMU process' >&2
  exit 1
fi
echo 'No B09-29 QEMU process remains.' >>"$O/qemu-after.txt"

