#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-18/out/commands.sh'
# Replay the two original kernels, then two independent SH4 userspaces in sequence.
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-18"
export RUN=$PWD W=$PWD/_work/current S=$PWD/out PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
sha256sum -c "$S/sample.sha256"
export O="$S/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir "$O"
echo "Logs in $O"
# Atomic lock. Never remove a pre-existing workspace in a replay.
mkdir "$RUN/_work"
snapshot(){
    { pgrep -a qemu-system || :; } | awk '/B04-18/{print;next} {print $1,$2,"(unrelated)"}'
}
cleanup(){
    cd "$RUN"
    rm -rf -- "$RUN/_work"
    sha256sum -c "$S/sample.sha256" >"$O/sample-after.txt"
    snapshot > "$O/pgrep-after.txt"
}
trap cleanup EXIT
mkdir "$W" "$TMPDIR" "$XDG_CACHE_HOME" "$W"/{deps,kernel,3800D,target} "$O/secondary"
snapshot >"$O/pgrep-before.txt"
{
    date -u; hostname; uname -a
    command -v qemu-system-sh4 cpio curl dpkg-deb ss
    "$PY" --version; qemu-system-sh4 --version; curl --version
    sha256sum emu_boot_probe.py
} >"$O/environment.txt"
(
    cd "$HOME/IotAgentQemu"
    "$PY" "$RUN/emu_boot_probe.py" --help
) >"$O/help.txt"
unzip -q sample.fw -d "$W/zip"
for n in 3800D target; do
    tar --no-same-owner -xzf "$W/zip/$n.tgz" -C "$W/$n"
done
bash "$S/inventory.sh"
rc=0
(
    cd "$HOME/IotAgentQemu"
    "$PY" "$RUN/emu_boot_probe.py" --rootfs "$W/target/target" --probe "GET /" --json "$O/boot.json"
) >"$O/boot.log" 2>&1 || rc=$?
echo "$rc" >"$O/boot.exit"
# UnsupportedArch prints JSON to stdout and returns before the helper writes its JSON file.
if [[ ! -s $O/boot.json ]] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
    cp "$O/boot.log" "$O/boot.json"
fi
bash "$S/original.sh"
printf 'info mtree\nquit\n' | timeout -k 2 10 qemu-system-sh4 -S -M r2d -m 64M -display none -serial null -serial null -monitor stdio -nic none >"$O/mtree.txt" 2>&1
(
    cd "$S/runtime"
    sha256sum -c "$S/packages.sha256" | tee "$O/packages-check.txt"
    while read -r hash file; do
        case "$file" in
            *.deb) dpkg-deb -x "$file" "$W/deps" ;;
            zImage) cp "$file" "$W/kernel/" ;;
        esac
    done <"$S/packages.sha256"
)
# Each runner waits for its own process, including on timeout, before the next guest.
(
    export O="$O/secondary"
    bash "$S/build.sh" 3800D >"$O/build.log" 2>&1
    "$PY" "$S/run.py" 3800D
)
bash "$S/build.sh" target >"$O/build.log" 2>&1
"$PY" "$S/run.py" target
"$PY" "$S/check.py" "$O" | tee "$O/check.txt"
