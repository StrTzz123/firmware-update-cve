#!/bin/bash
# Build the lab guest image for B04-17 (cwd = _work/emu). Recipe of the Codex pass
# (~/lab_runs/B04-17/out/{packages.py,make-base.sh,make-initrd.sh,init}); the vendor
# tree is installed at the paths upgrade.sh uses. Downloads are verified against the
# signed Ubuntu InRelease files and per-package SHA-256.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
py=$HOME/.conda/envs/iotverify/bin/python
test -f _work/payload/upgrade.sh || { echo 'run unpack first'; exit 1; }
r=$PWD/_work/rootfs
mkdir -p "$r/usr/local/bin"
for i in jdk tomcat; do mv "_work/trees/$i/$i" "$r/usr/"; done
mv _work/trees/6000V/6000V "$r/usr/tomcat/webapps/"
for i in sdk mserver mserver-rtsp; do mv "_work/trees/$i/$i" "$r/usr/local/"; done
install -m 755 _work/payload/pbi_app_daemon.sh "$r/usr/local/bin/"
mkdir -p "$PWD/_work/tmp"
export TMPDIR=$PWD/_work/tmp
"$py" -I out/packages.py >out/packages.log 2>&1
bash out/make-base.sh >out/build.log 2>&1
bash out/make-initrd.sh
ls -l _work/guest.cpio _work/kernel/boot/
