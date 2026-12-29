#!/bin/bash
# B04-17 (PBI DIH-1000X) end-to-end reproduction in an isolated x86-64 QEMU/KVM guest.
#
# usage: bash poc/reproduce.sh <firmware.upg> <workdir> <outdir>
#   e.g. bash poc/reproduce.sh \
#          "~/FirmwareUpdateAudit/downloads/batch_04/pbi/1000X-1.1.1.5-b1-20220512(1).upg" _work/rerun _work/rerun_out
# 1. parses the .upg container and unpacks its six *.tar.xz payloads (stdlib only)
# 2. builds the PoC packages (poc/mk_poc_upg.py)
# 3. assembles the vendor tree at the paths upgrade.sh uses and builds a lab initramfs
#    (Codex recipe: Ubuntu jammy kvm kernel + bionic user space + MySQL 5.7 from the
#    Tsinghua Ubuntu mirror, signature/SHA-256 verified; vendor classes/JSPs unmodified,
#    throw-away database account instead of the vendor MySQL root password)
# 4. boots ONE VM (restrict=on, hostfwd on 127.0.0.1), runs poc/poc.py, dumps the guest
#    evidence over the serial console and powers the VM off.
# Needs: qemu-system-x86_64, /dev/kvm (pass TCG=1 for tcg), curl, dpkg-deb, gpgv,
#        ~/.conda/envs/iotverify/bin (cpio, zstd, python), network access to the mirror.
set -euo pipefail
fw=$1
w=$2
o=$3
here=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
py=$HOME/.conda/envs/iotverify/bin/python
test -f "$fw" || { echo "firmware not found: $fw" >&2; exit 2; }
test -e "$w" && { echo "workdir exists: $w (choose a new one)" >&2; exit 2; }
if pgrep -a qemu-system | grep -F 'DIH-1000X__B04-17-6000V'; then echo 'B04-17 VM already running' >&2; exit 2; fi
mkdir -p "$w" "$o" "$w/emu/out"
echo "== [1/4] unpack $(basename "$fw")"
"$py" -I "$here/unpack_upg.py" "$fw" "$w/emu/_work" | tee "$o/unpack.log"
echo "== [2/4] build PoC packages"
"$py" -I "$here/mk_poc_upg.py" "$w/crafted" | tee "$o/crafted.log"
echo "== [3/4] build lab guest image"
cp "$here"/emu/{build.sh,run_poc.py,guest.sh,init,lab-time,make-base.sh,make-initrd.sh,packages.py} "$w/emu/out/"
cp "$here/poc.py" "$w/emu/out/poc.py"
( cd "$w/emu" && bash out/build.sh ) >"$o/build.log" 2>&1
tail -n 3 "$o/build.log"
echo "== [4/4] boot VM, run PoC, collect evidence"
( cd "$w/emu" && "$py" -I out/run_poc.py --pocdir "$w/crafted" --out "$o" --accel "${ACCEL:-kvm}" ) | tee "$o/run.log"
echo "== done: transcript $o/transcript.txt, guest evidence $o/evidence.txt"
