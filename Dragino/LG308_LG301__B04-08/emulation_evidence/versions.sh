#!/usr/bin/env bash
set -eu
source "$HOME/lab_runs/B04-08/out/env.sh"
{
    date -u
    uname -sr
    "$HOME/.conda/envs/iotverify/bin/python" --version
    qemu-system-mips --version
    /usr/bin/curl -q --version
    unsquashfs -version || :
    file --version
    readelf --version
    sha256sum "$HOME"/datasets/kernels/mipseb/{vmlinux-4.19.0-21-4kc-malta,modules/mii.ko,modules/pcnet32.ko} emu_boot_probe.py
} > "$OUT/versions.txt" 2>&1
