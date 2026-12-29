#!/usr/bin/env bash
# build_lab.sh <lab_dir> <firmware.tar.gz> <emulation_evidence_dir> <poc_dir>
#
# Rebuilds the guest tree of the B16-29 lab inside <lab_dir> (scratch; delete afterwards):
#   1. the vendor package is unpacked and staged the way the Codex pass did it
#      (emulation_evidence/*.sh, copied unmodified, only $LAB differs) — Debian bookworm armhf
#      busybox / glibc 2.36 / libssl 1.0.2 are downloaded into <lab_dir>/_work and never installed
#      on the host; SONAME-only stubs are built for three libraries the package does not ship;
#   2. prep_lab.sh adds the stand-ins for unzipapp/checkldf, the ext4 modules and the lab init.
# The firmware file is only read. Run from the report_dir:
#   bash poc/emu/build_lab.sh _work/lab ../../downloads/batch_16/snr/79831123.tar.gz emulation_evidence poc
set -euo pipefail
umask 022
LAB="$(realpath -m "$1")"; FW="$(realpath "$2")"; EV="$(realpath "$3")"; POC="$(realpath "$4")"
mkdir -p "$LAB/out" "$LAB/_work/tmp" "$LAB/_work/cache"
cd "$LAB"
[ -e sample.fw ] || ln -s "$(realpath "$FW")" sample.fw
[ -e emu_boot_probe.py ] || cp "$HOME/lab_runs/B16-29/emu_boot_probe.py" emu_boot_probe.py 2>/dev/null \
    || cp "$HOME/FirmwareUpdateAudit/tools/emu/emu_boot_probe.py" emu_boot_probe.py
for f in extract.sh stage.sh fetch.sh compat.sh softdog.sh board-prepare.sh virt-spi.py ready.sh configure.sh \
         network.cfg armhf-packages.txt sample.sha256 guest-init.sh guest-init-ready.sh check-libs.py board-init.sh; do
    [ -e "out/$f" ] || cp "$EV/$f" "out/$f"
done
echo "$(sha256sum "$FW" | cut -d' ' -f1)  sample.fw" > out/sample.sha256
export LAB
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export TMPDIR="$LAB/_work/tmp" XDG_CACHE_HOME="$LAB/_work/cache" PYTHONDONTWRITEBYTECODE=1
echo "== sha256"; sha256sum -c out/sample.sha256
echo "== extract"; bash out/extract.sh
echo "== fetch"; bash out/fetch.sh > out/packages.log 2>&1
echo "== stage"; rm -rf "$LAB/_work/guest"; bash out/stage.sh
echo "== compat"; bash out/compat.sh > out/compat-build.txt 2>&1
echo "== softdog"; bash out/softdog.sh > out/softdog.log 2>&1
echo "== board"; bash out/board-prepare.sh > out/board-prepare.log 2>&1
python out/virt-spi.py >> out/board-prepare.log 2>&1
echo "== ready"; bash out/ready.sh
echo "== configure"; bash out/configure.sh
echo "== prep"; bash "$POC/emu/prep_lab.sh" "$LAB" "$POC"
echo "BUILD_OK $(date -u +%H:%M:%S)"
