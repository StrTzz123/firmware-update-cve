#!/usr/bin/env bash
. "$HOME/lab_runs/B16-11/out/env.sh"
sha256sum sample.fw emu_boot_probe.py > "$O/checksums.before"
{
  7z x -o"$W/unpack" sample.fw
  7z x -o"$W/parts" "$W"/unpack/*.bin
  mkdir -p "$W/fs" "$W/runtime-files"
  binwalk "$W"/parts/*.img > "$O/parts.log"
  for i in "$W"/parts/*.img; do
    f=${i##*/}; p=${f%%-*}
    tail -c +65 "$i" >"$W/fs/$p.cramfs"
    7z x -o"$W/$p" "$W/fs/$p.cramfs"
  done
  tar -xf "$W/user/bin/Sofia.tar.lzma" -C "$W/runtime-files"
  tar -xf "$W/user/lib/modules.tar.lzma" -C "$W/runtime-files"
  "$PY" "$O/assemble.py"
} > "$O/unpack.log" 2>&1
bash "$O/layout.sh"
"$PY" "$O/check-parts.py" > "$O/partition-checks.txt"
for i in _work/fs/*.cramfs; do
  7z t "$i" | grep -E 'Everything is Ok|Tail Size|^Path = |^Files: |^Folders: '
done > "$O/cramfs-test.txt"
