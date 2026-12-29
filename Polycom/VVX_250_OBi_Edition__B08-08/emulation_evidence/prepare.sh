#!/usr/bin/env bash
# Tsinghua / B08-08。复现写入独立的 out/replay.*。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-08"
export BASE=$PWD
export W="$BASE/_work" O="$BASE/out"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" GOCACHE="$W/go-cache" GOPATH="$W/go" GOTMPDIR="$W/tmp" GOTELEMETRY=off PYTHONDONTWRITEBYTECODE=1
ulimit -c 0
R="$W/rootfs"
iso=(bwrap --die-with-parent --ro-bind / / --bind "$W" "$W" --dev /dev --unshare-pid --unshare-net --unshare-ipc)

expected=bf102ca89feab5b83aaf6808004aac7f93ceb0fc52850e2dadbd8ed1dda7f2fe
printf '%s  sample.fw\n' "$expected" | sha256sum -c -
[[ -d "$O" && ! -L "$O" ]]

prepare() {
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"

# 仅适用于上述 SHA-256。7z 报告首个 gzip 后还有数据，下面单独提取。
printf 'start=%s\n' "$(date -Is)" > "$O/run.status"
pgrep -a qemu-system > "$O/pgrep.before" || :
sha256sum sample.fw > "$O/sample.before"
(cd "$HOME/IotAgentQemu" && "${iso[@]}" --bind "$W/tmp" /tmp -- "$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" --help) >"$O/probe-help.txt" 2>&1
HOME="$W" binwalk sample.fw > "$W/scan.txt" 2>&1
HOME="$W" 7z l sample.fw > "$W/7z-outer.txt" 2>&1 || grep -q 'There are data after the end of archive' "$W/7z-outer.txt"
dd if=sample.fw of="$W/kernel.gz" iflag=skip_bytes,count_bytes bs=1M skip=17224 count=10363166 status=none
7z x -so -tgzip "$W/kernel.gz" > "$W/kernel.bin"
"$HOME/.conda/envs/iotverify/bin/python" - "$W" <<'PY'
from pathlib import Path
import sys,zlib
w=Path(sys.argv[1])
with open("sample.fw","rb") as f:
    f.seek(10380576)
    d=zlib.decompressobj()
    payload=d.decompress(f.read(), 256*1024*1024)
    assert d.eof
    print('zlib payload:',len(payload),'bytes; unused:',len(d.unused_data))
    (w/'payload.bin').write_bytes(payload)
PY
file "$W/kernel.bin" "$W/payload.bin"
HOME="$W" binwalk "$W/kernel.bin" > "$W/kernel.scan" 2>&1
"$HOME/.conda/envs/iotverify/bin/python" - "$W" <<'PY'
import sys,pathlib,zlib
w=pathlib.Path(sys.argv[1])
data=(w/'kernel.bin').read_bytes()[102048:]
d=zlib.decompressobj(31)
archive=d.decompress(data,256*1024*1024)
assert d.eof
print('inner gzip bytes:', len(data)-len(d.unused_data),'unpacked:',len(archive))
(w/'initramfs.gz').write_bytes(data[:len(data)-len(d.unused_data)])
PY
7z x -so -tgzip "$W/initramfs.gz" > "$W/initramfs.bin"
file "$W/initramfs.bin"
cpio -itv --quiet < "$W/initramfs.bin" > "$W/cpio-ls.txt"
dd if="$W/payload.bin" of="$W/app.ubifs" bs=1M iflag=skip_bytes skip=600 status=none
mkdir "$R"
awk '/^[cb]/{print substr($NF,2)}' "$W/cpio-ls.txt" > "$W/device-nodes"
"${iso[@]}" --chdir "$R" -- cpio -idm --quiet --no-preserve-owner --no-absolute-filenames -f -E "$W/device-nodes" < "$W/initramfs.bin" 2>"$W/cpio.log"
"${iso[@]}" -- ubireader_extract_files -o "$W/application" "$W/app.ubifs" > "$W/ubi.log" 2>&1
rmdir "$R/usr/local"
mv "$W/application" "$R/usr/local"
main=usr/local/root/obi/obiapp
# UBIFS 提取器默认不还原执行位。仅修复副本内的 ELF 和带解释器的脚本。
python - "$R/usr/local" <<'PY'
import sys
from pathlib import Path
for p in Path(sys.argv[1]).rglob('*'):
    if p.is_symlink() or not p.is_file(): continue
    with p.open('rb') as f: magic=f.read(4)
    if magic == b'\x7fELF' or magic[:2]==b'#!': p.chmod(p.stat().st_mode | 0o111)
PY

{
    echo '=== sample.fw ==='
    sha256sum sample.fw
    cat "$W/scan.txt"
    echo "=== board / kernel ==="
    strings "$W/kernel.bin" | grep -Ei '^Linux version |^Machine: |^DaVinci|^OMAP[0-9]|^TI DaVinci' | head -30 || :
    echo '=== 7z l sample.fw (gzip member) ==='
    cat "$W/7z-outer.txt"
    echo '=== kernel.bin / binwalk (gzip) ==='
    grep 'gzip compressed data' "$W/kernel.scan"
    file "$W/initramfs.bin" "$W/app.ubifs"
    cat "$W/cpio.log" "$W/ubi.log"
    echo '=== 启动脚本节选 ==='
    (cd "$R"
     grep -nHE '(/usr/local/etc/init.d/rcS|/usr/local/etc/rcS.d/S|cd /usr/local/root/obi|^\./obi\.sh|^\./obiapp)' etc/rcS.d/launchapp usr/local/etc/init.d/rcS usr/local/etc/rcS.d/S90spipguicore usr/local/root/obi/obi.sh
     echo '=== 主程序 ==='
     file "$main"
     readelf -h "$main"
     readelf -d "$main" | grep NEEDED
     echo '=== initramfs 入口与启动器 ==='
     ls -ld init sbin/init
     for prog in bin/busybox usr/bin/polylauncher; do file "$prog"; readelf -h "$prog"; done
     echo '=== 合并后根目录（仿真前，UBIFS 位于 ./usr/local，UBIFS 的 ELF 及脚本已加执行位）==='
     printf '类型\t权限\t字节\t路径\t链接目标\n'
     LC_ALL=C find . -mindepth 1 -printf '%y\t%m\t%s\t%p\t%l\n' | LC_ALL=C sort -t $'\t' -k4,4
     echo '=== 实际条目数量 ==='
     find . -mindepth 1 -printf '%y\n' | LC_ALL=C sort | uniq -c
    )
    echo '=== CPIO 中未创建设备节点的原始条目 ==='
    grep -E '^[cb]' "$W/cpio-ls.txt"
} > "$O/layout.txt"

printf 'probe_start=%s\n' "$(date -Is)" >> "$O/run.status"
probe_rc=0
(
    cd "$HOME/IotAgentQemu"
    timeout -k 8s 360s "${iso[@]}" --bind "$O" "$O" --bind "$W/tmp" /tmp -- \
        "$HOME/.conda/envs/iotverify/bin/python" "$BASE/emu_boot_probe.py" \
        --rootfs "$R" --probe "GET /" --json "$O/boot.json"
) </dev/null > "$O/boot.log" 2>&1 || probe_rc=$?
printf 'probe_rc=%s\nprobe_end=%s\n' "$probe_rc" "$(date -Is)" >> "$O/run.status"

if [ ! -s "$O/boot.json" ]; then
    "$HOME/.conda/envs/iotverify/bin/python" - "$O/boot.log" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    assert json.load(f)['outcome'] in ('NoWebDaemon','UnsupportedArch','KernelMissing')
PY
    cp "$O/boot.log" "$O/boot.json"
    echo 'boot_json_source=boot.log' >> "$O/run.status"
fi


}
