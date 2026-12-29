#!/usr/bin/env bash
set -eu
{
date -Is
uname -smr
for tool in binwalk unsquashfs 7z clang ld.lld python readelf curl ss qemu-system-aarch64; do command -v "$tool"; done
qemu-system-aarch64 --version; clang --version; python --version
curl -q --version
sha256sum sample.fw emu_boot_probe.py
} > "$O/environment.txt"
