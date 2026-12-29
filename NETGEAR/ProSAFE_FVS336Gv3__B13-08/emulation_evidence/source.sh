#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-08/_work"
fetch_file() {
  echo "$1"
  curl -q -fsSL --connect-timeout 15 --max-time 210 --retry 2 "$1" -o "$2"
  echo "$3  $2" | sha256sum -c -
}
fetch_file https://download.qemu.org/qemu-10.2.1.tar.xz qemu-10.2.1.tar.xz a3717477d8e2c84d630bfffbc20f6cd3293eb45aa1e6dac6d0cc27689991c9e1
fetch_file https://archive.ubuntu.com/ubuntu/pool/main/libs/libslirp/libslirp-dev_4.9.1-1ubuntu1.1_amd64.deb slirp.deb 75f1f23bbb61fff3c267c0cb77d1d657f7122ca17fff63a3f412fb8aa19d97b8
fetch_file https://archive.ubuntu.com/ubuntu/pool/main/d/device-tree-compiler/libfdt-dev_1.7.2-2ubuntu1_amd64.deb fdt.deb f265b68fd2aee0bdf5e383e12258ff8ac6377301034d2109bcd0825d0b8461f6
dpkg-deb -x slirp.deb deps
dpkg-deb -x fdt.deb deps
tar -xJf qemu-10.2.1.tar.xz --exclude='qemu-10.2.1/roms/*/*' --exclude='qemu-10.2.1/tests/*/data/*' --exclude='qemu-10.2.1/tests/tcg/*/*/*' --exclude='*/.git/*'
