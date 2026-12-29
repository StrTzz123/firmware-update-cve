#!/usr/bin/env bash
set -eu
"$PY" out/modes.py >>out/unpack.log
{
  cat out/sample.sha256
  7z l sample.fw
  file _work/920U/fw920U.rom _work/root.ubifs
  cat out/rom.txt
  cd _work/rootfs
  file boot/*
  for f in sbin/init.sysvinit bin/busybox bin/busybox.nosuid usr/bin/voip_daemon usr/bin/voip usr/bin/app_dsp data/content.cgi; do
    echo; file "$f"; readelf -h "$f"; readelf -A "$f"
  done
  echo; echo 'UBIFS listing (original mode uid:gid, extracted bytes, path, link target)'
  "$PY" - <<'PY'
import os, json, stat
for path,(mode,uid,gid) in sorted(json.load(open('../meta.json')).items()):
    dest=' -> '+os.readlink(path) if stat.S_ISLNK(mode) else ''
    print(f'{stat.filemode(mode)} {uid}:{gid} {os.lstat(path).st_size:10} /{path}{dest}')
PY
} >out/layout.txt
