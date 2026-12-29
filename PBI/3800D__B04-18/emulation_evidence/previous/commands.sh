#!/usr/bin/env bash
# On the remote host. Launch with ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-18/out/commands.sh'
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-18"
export RUN=$PWD W=$PWD/_work S=$PWD/out PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
sha256sum -c "$S/sample.sha256"
export O="$S/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir "$O"
echo "Logs in $O"
# Only clean up a newly created scratch directory owned by this invocation.
mkdir "$W" || exit 1
cleanup(){
    cd "$RUN"
    rm -rf -- "$RUN/_work"
    sha256sum -c "$S/sample.sha256" >"$O/sample-after.txt"
    pgrep -a qemu-system > "$O/pgrep-after.txt" || :
}
trap cleanup EXIT
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$W"/{pkg,deps,kernel,3800D,target}
pgrep -a qemu-system >"$O/pgrep-before.txt" || :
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
if [[ ! -s $O/boot.json ]] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
    cp "$O/boot.log" "$O/boot.json"
fi
bash "$S/original.sh"
(
    cd "$W/pkg"
    while IFS= read -r url; do
        curl -q -fLsS --connect-timeout 15 --max-time 600 --retry 2 -O "$url"
    done < "$S/packages.urls"
    sha256sum -c "$S/packages.sha256" | tee "$O/packages-check.txt"
    for i in *.deb; do dpkg-deb -x "$i" "$W/deps"; done
    tar -xzf sh4.tgz -C "$W/kernel"
)
bash "$S/build.sh" >"$O/build.log" 2>&1
"$PY" "$S/run.py"
