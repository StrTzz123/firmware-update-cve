#!/usr/bin/env bash
# From the workstation: ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-20 && bash out/commands.sh'
# Run only on this lab server, with this exact sample and installed QEMU build.
# Fresh evidence is written under out/replay-* without changing the original run.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B04-20"
unset FOLLOW_HOME LAB_NOR LAB_SNAPSHOT LAB_EMAC LAB_FPGA NOR_SAVE NOR_RESTORE MEDIA WITH_LOGIC WITH_CONFIG SCRIPT DELAYS
echo '2f174977c5420b4f2a7c5792f8976fc273e5f841c5d2155c0824a9b1e45c4835  sample.fw' | sha256sum -c -
qemu-system-arm --version | grep -F 'version 10.2.1 (Debian 1:10.2.1+ds-1ubuntu3.3)'
if pgrep -af '^([^ ]*/)?qemu-system-.*(QT242|B04-20)'; then exit 1; fi
[[ ! -L _work && ! -L out && ! -e _work/qt242 ]]
mkdir -p _work
mkdir _work/qt242
E="out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$E/fixture"
finish() {
    local rc=$?
    trap - EXIT
    pgrep -a qemu-system | grep -E 'QT242|B04-20' >"$E/pgrep.after.txt" || true
    if [[ ! -s "$E/pgrep.after.txt" ]]; then
        rm -rf -- "$HOME/lab_runs/B04-20/_work/qt242"
        rmdir _work 2>/dev/null || true
    else
        echo 'A QT242 VM still exists. Retaining its work files.' >&2
        rc=1
    fi
    sha256sum sample.fw >"$E/sample.after.txt"
    exit "$rc"
}
trap finish EXIT
for f in out/qt242/*.{py,c,sh,uart}; do
    sed "s|out/qt242|$E|g" "$f" > "$E/${f##*/}"
done
cp out/qt242/fixture/boot.cfg "$E/fixture/"
source "$E/env.sh"
D=_work/qt242
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$D/home"
echo "Output under $LAB/$E"
bash "$E/record.sh"
bash "$E/metadata.sh"
grep -F '"UnsupportedArch"' "$E/boot.log"
# NOR is created by the actual guest. No hardware image is accessed.
NOR_SAVE=1 DELAYS='0.3 2 10 12' bash "$E/vm.sh" format
sha256sum "$D/flash.bin" >"$E/format/flash.sha256"
grep -aF 'loaded = 0' "$E/format/usart0.log"
NOR_RESTORE=1 DELAYS='0.25 2 4 5' bash "$E/vm.sh" reboot
grep -aF 'Attached to DosFs done' "$E/reboot/usart0.log"
NOR_RESTORE=1 DELAYS='0.25 2 5 6' SCRIPT="$E/inspect.uart" bash "$E/vm.sh" inspect
# The first file is the original card.cfg. The second is our synthetic boot.cfg.
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 DELAYS='0.25 1.9 5 7.5' SCRIPT="$E/install.uart" bash "$E/vm.sh" install
grep -aF 'find cardId 80' "$E/install/usart0.log"
sha256sum "$D/flash.bin" >"$E/install/flash.sha256"
# Optional diagnostic: manual loading, separate from the automatic boot evidence.
if [[ ${EXTRA_DIAGNOSTICS:-0} == 1 ]]; then
    NOR_RESTORE=1 MEDIA=1 DELAYS='0.25 2 6 9 9' SCRIPT="$E/module.uart" bash "$E/vm.sh" module
fi
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 WITH_CONFIG=1 DELAYS='0.25 2 6 9' SCRIPT="$E/fixture.uart" bash "$E/vm.sh" fixturetest
grep -aF 'value = 163 =' "$E/fixturetest/usart0.log"
NOR_RESTORE=1 NOR_SAVE=1 MEDIA=1 WITH_LOGIC=1 DELAYS='0.25 3 10 22 24 7' SCRIPT="$E/populate.uart" bash "$E/vm.sh" populate
sha256sum "$D/flash.bin" >"$E/populate/flash.sha256"
# Each later VM starts from the same volatile, populated image.
if [[ ${EXTRA_DIAGNOSTICS:-0} == 1 ]]; then
    bash "$E/status.sh" auto
    LAB_EMAC=1 DELAYS='0.25 2 8 9' bash "$E/status.sh" macb
    LAB_FPGA=1 LAB_EMAC=1 DELAYS='0.3 2 10 16 15 20' SCRIPT="$E/logic.uart" bash "$E/status.sh" logic
fi
if [[ ${EXTRA_DIAGNOSTICS:-0} == 1 ]]; then bash "$E/full.sh" full; fi
bash "$E/final.sh"
bash "$E/report.sh" final
python "$E/index.py"
cat "$E/probes.txt"
