#!/bin/bash
# SSH entry point from the client
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-23/out/commands.sh'
# One fresh output directory per replay. Reference run remains untouched.
set -euo pipefail
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$HOME/lab_runs/B13-23"
base="$PWD/out"
export B13_REPLAY="replay-$(date +%Y%m%d-%H%M%S)-$$"
source "$base/env.sh"
exec 9<"$base"
flock -n 9
sha256sum -c "$base/sample.sha256"
[[ "$OUT" == "$base/$B13_REPLAY" && "$W" == "$LAB/_work" && ! -e "$W" && ! -L "$W" ]]
mkdir "$OUT"
echo "Outputs in $OUT"
cp "$base"/*.py "$base"/*.sh "$base/qemu-system-arm" "$OUT/"
for mode in native virt dual pon boardread; do
    mkdir "$OUT/$mode"
    cp "$base/$mode/"*.sh "$OUT/$mode/"
done
mkdir "$W"
cleanup_b13() {
    # Only clean our own workspace and only after QEMU has exited.
    if bash "$OUT/check.sh" >"$OUT/before-cleanup.txt"; then
        rm -rf -- "$LAB/_work"
        bash "$OUT/check.sh" | tee "$OUT/cleanup.txt"
    else
        cat "$OUT/before-cleanup.txt" >&2
        return 1
    fi
}
trap cleanup_b13 EXIT
mkdir -p "$W"/{home,cache,tmp,config}
sha256sum sample.fw >"$OUT/sample.sha256"
HOME="$W/home" binwalk sample.fw >"$OUT/binwalk.txt" 2>&1
bash "$OUT/unpack.sh"
bash "$OUT/layout.sh"
bash "$OUT/platform.sh"
"$PY" "$OUT/image-info.py" >"$OUT/kernel.txt"
# probe.sh runs from ~/IotAgentQemu, invokes the original emu_boot_probe.py
# with --rootfs "$ROOT" --probe "GET /" --json "$OUT/boot.json" >"$OUT/boot.log" 2>&1.
# Its wrapper adds restrict=on and mirrors serial output to boot.console.log.
bash "$OUT/probe.sh" &
probe_pid=$!
while kill -0 "$probe_pid" 2>/dev/null; do
    if [[ -f "$OUT/boot.console.log" ]] && grep -aq 'netstat -lntup' "$OUT/boot.console.log"; then
        if bash "$OUT/boot-curl.sh"; then break; fi
    fi
    sleep 1
done
wait "$probe_pid"
bash "$OUT/check.sh"
bash "$OUT/one.sh" native
# "virt" occasionally reaches the host wall clock limit before it writes a PROBE marker.
bash "$OUT/one.sh" virt &
virt_pid=$!
while kill -0 "$virt_pid" 2>/dev/null; do
    if [[ -f "$OUT/virt/console.log" ]] && grep -aq 'eth0 .*Link encap' "$OUT/virt/console.log"; then
        if bash "$OUT/current-curl.sh" virt; then break; fi
    fi
    sleep 1
done
wait "$virt_pid"
bash "$OUT/one.sh" dual
bash "$OUT/stock.sh"
bash "$OUT/one.sh" pon
bash "$OUT/one.sh" boardread
"$PY" "$OUT/combine.py"
