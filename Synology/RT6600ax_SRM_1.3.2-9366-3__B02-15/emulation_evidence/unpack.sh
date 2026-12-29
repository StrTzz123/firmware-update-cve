#!/usr/bin/env bash
set -euo pipefail
cd "$B"
date -Is > "$O/start.txt"
sha256sum sample.fw > "$O/sample.sha256"
sha256sum emu_boot_probe.py >> "$O/start.txt"
"$PY" emu_boot_probe.py --help > "$O/probe_help.txt" 2>&1
mkdir -p "$W"/{packages,rootfs,control}
tar --no-same-owner -xzf sample.fw -C "$W/packages"
cp "$W/packages/DSM-Security.json" "$O/DSM-Security.json"
"$PY" - "$W" > "$O/package_order.txt" <<'PY'
import sys, pathlib,json
p=pathlib.Path(sys.argv[1])/'packages'
m=json.loads((p/'DSM-Security.json').read_text())
print('#',m['unique'],m['dsmversion'],m['builddate'])
seen=set()
for s in sorted(m['smallupdate'],key=lambda x:x['version']):
    for pkg in s['proj']:
        name=pkg['url'].rsplit('/',1)[-1]
        assert name.endswith('.deb') and name not in seen
        print(s['version'],'extract' if (p/name).is_file() else 'absent',name)
        seen.add(name)
assert not {f.name for f in p.glob('*.deb')}-seen
PY
{
  file sample.fw
  cat "$O/sample.sha256"
  tar tzvf sample.fw
  cat "$O/package_order.txt"
  while read -r stage action d; do
    [[ "$action" == extract ]] || continue
    echo "====== $d ======"
    dpkg-deb -f "$W/packages/$d" Package Version Architecture
    dpkg-deb -c "$W/packages/$d"
    dpkg-deb -x "$W/packages/$d" "$W/rootfs"
    dpkg-deb -e "$W/packages/$d" "$W/control/${d%.deb}"
  done < "$O/package_order.txt"
  cd "$W/rootfs"
  echo '====== merged tree (mode, size, path, link) ======'
  find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  echo '====== file ======'
  find . -type f -print0 | LC_ALL=C sort -z | xargs -0 file
  echo '====== ELF headers, interpreters, direct dependencies ======'
  while IFS= read -r -d '' f; do
    [[ "$(head -c4 "$f" | od -An -tx1 | xargs)" == '7f 45 4c 46' ]] || continue
    echo "====== $f ======"
    file "$f"
    readelf -h "$f"
    readelf -lW "$f" | grep -E 'INTERP|interpreter' || :
    readelf -dW "$f" | grep 'NEEDED' || :
  done < <(find . -type f -print0 | LC_ALL=C sort -z)
} > "$O/layout.txt" 2>&1
