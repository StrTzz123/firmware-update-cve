#!/usr/bin/env bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export LAB=$HOME/lab_runs/B04-20
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$LAB/_work/qt242/tmp" XDG_CACHE_HOME="$LAB/_work/qt242/cache" XDG_CONFIG_HOME="$LAB/_work/qt242/home/.config" XDG_DATA_HOME="$LAB/_work/qt242/home/.local/share"
export PYTHONNOUSERSITE=1
export LC_ALL=C
umask 077
export LC_ALL=C.UTF-8
export PKG="$LAB/_work/qt242/unpack/平台产品线_研发九部_QT242_V4.2.3_下发/07_升级文件/QT242_V4.2.3"
export TREE="$PKG/ftp file" ROM="$PKG/ftp file/QT242/vxWorks_romCompress.bin" APP="$PKG/ftp file/IPQAM_QT242/IPQAM_QT242.out"
