#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-02"
B=$PWD
export TMPDIR=$B/_work/tmp XDG_CACHE_HOME=$B/_work/cache XDG_CONFIG_HOME=$B/_work/config PYTHONDONTWRITEBYTECODE=1
cd _work
get() { curl -q --retry 2 --connect-timeout 12 --max-time 180 -fsSL "$1" -o "$2"; }
mirror=https://mirrors.tuna.tsinghua.edu.cn
get "$mirror/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb" busybox.deb
get "$mirror/debian/pool/main/f/flex/flex_2.6.4-8.2_amd64.deb" flex.deb
get "$mirror/kernel/v6.x/linux-6.6.166.tar.xz" linux-6.6.166.tar.xz
echo 'b8711627ab54b5bb81f62125a1d811b935640822151b6fa4e9e2598142e974e8  linux-6.6.166.tar.xz' | sha256sum -c -
echo "061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  busybox.deb" | sha256sum -c -
echo "da3fd55dbb6aff4f7b3187580813e0ef707d0c596402e37c8fd144df60003636  flex.deb" | sha256sum -c -
sha256sum busybox.deb flex.deb linux-6.6.166.tar.xz
dpkg-deb -x busybox.deb bb
dpkg-deb -x flex.deb flex
date -u
tar -xJf linux-6.6.166.tar.xz
date -u
