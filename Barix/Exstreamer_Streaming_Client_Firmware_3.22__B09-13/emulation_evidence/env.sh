#!/usr/bin/env bash
date -u
uname -smr
python -V
python -c 'import capstone;print("capstone",capstone.__version__)'
qemu-system-i386 --version
curl --version | head -1
tcpdump --version
for t in qemu-system-i386 python unzip file readelf objdump; do command -v "$t"; done
qemu-system-i386 -machine help
