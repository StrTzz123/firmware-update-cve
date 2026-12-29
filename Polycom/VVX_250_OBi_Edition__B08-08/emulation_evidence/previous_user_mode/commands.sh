#!/usr/bin/env bash
# 在 Tsinghua 上运行。已有输出时，重放记录写到 out/replay.*，保留首次记录。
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
mkdir "$W"  # 不接管已有的工作目录
cleanup() {
    cd "$BASE"
    rm -rf -- "$BASE/_work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if [[ -n "$(find "$O" -mindepth 1 -maxdepth 1 ! -name commands.sh -print -quit)" ]]; then
    O=$(mktemp -d "$O/replay.XXXXXXXX")
fi
printf 'Results in %s\n' "$O"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"

# 仅适用于上述 SHA-256。7z 报告首个 gzip 后还有数据，下面单独提取。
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
chmod u+x "$R/$main"

{
    echo '=== sample.fw ==='
    sha256sum sample.fw
    cat "$W/scan.txt"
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
     echo '=== 合并后根目录（仿真前，UBIFS 位于 ./usr/local，主程序加 u+x）==='
     printf '类型\t权限\t字节\t路径\t链接目标\n'
     LC_ALL=C find . -mindepth 1 -printf '%y\t%m\t%s\t%p\t%l\n' | LC_ALL=C sort -t $'\t' -k4,4
     echo '=== 实际条目数量 ==='
     find . -mindepth 1 -printf '%y\n' | LC_ALL=C sort | uniq -c
    )
    echo '=== CPIO 中未创建设备节点的原始条目 ==='
    grep -E '^[cb]' "$W/cpio-ls.txt"
} > "$O/layout.txt"

printf 'start=%s\n' "$(date -Is)" > "$O/run.status"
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

if [[ "$probe_rc" -eq 0 ]]; then
    printf '%s  sample.fw\n' "$expected" | sha256sum -c - >> "$O/run.status"
    exit 0
fi

# 只在解包目录中重现 obi.sh 的目录和动态库链接，不执行设备启动脚本。
(
    cd "$R"
    mkdir -p ffs0/scratch tmp/obi
    ln -s /usr/local/root/obi obi
    ln -s /ffs0/scratch scratch
    ln -s /usr/local/root/obi/data data
    ln -s /tmp/obi var/tmp
    ln -s /usr/local/root/obi/skyline-directfbrc etc/directfbrc
    cd usr/local/lib
    ln -s /obi/libldap-2.4.so.2.10.2 libldap-2.4.so.2
    ln -s /obi/liblber-2.4.so.2.10.2 liblber-2.4.so.2
    ln -s /obi/libsasl2.so.2.0.25 libsasl2.so.2
    ln -s /obi/libopus.so.0.7.0 libopus.so.0
    ln -s /obi/liblldpctl.so.4.3.0 liblldpctl.so.4.3.0
    ln -s /usr/local/lib/liblldpctl.so.4.3.0 liblldpctl.so.4
    ln -s /obi/libmpg123.so.0.41.0 libmpg123.so.0.41.0
    ln -s /usr/local/lib/libmpg123.so.0.41.0 libmpg123.so.0
)

# 此时隔离环境内的 / 就是主机的 "$R"。只运行这一个用户态进程。
printf 'qemu_start=%s\n' "$(date -Is)" >> "$O/run.status"
arm_rc=0
timeout -k 5s 30s bwrap --die-with-parent --new-session --unshare-pid --unshare-net \
    --unshare-ipc --unshare-uts --clearenv --setenv PATH /bin:/sbin:/usr/bin:/usr/sbin:/usr/local/bin \
    --setenv HOME /root --setenv LD_LIBRARY_PATH /lib:/usr/lib:/usr/local/lib \
    --bind "$R" / --ro-bind /usr/bin/qemu-arm /usr/bin/qemu-arm --dev /dev \
    --chdir /usr/local/root/obi --json-status-fd 3 -- /usr/bin/qemu-arm -L / "/$main" \
    3>"$O/qemu.status.jsonl" </dev/null >"$O/output.txt" 2>&1 || arm_rc=$?
printf 'qemu_rc=%s\nqemu_end=%s\n' "$arm_rc" "$(date -Is)" >> "$O/run.status"

"$HOME/.conda/envs/iotverify/bin/python" - "$O" >> "$O/run.status" <<'PY'
from pathlib import Path
import json,sys
out=Path(sys.argv[1])
events=[json.loads(s) for s in (out/'qemu.status.jsonl').read_text().splitlines() if s.strip()]
pid=events[0]['child-pid']
ns='pid:[%s]'%events[0]['pid-namespace']
members=[]
for p in Path('/proc').glob('[0-9]*'):
    try:
        if str((p/'ns/pid').readlink())==ns:
            members.append(p.name)
    except (OSError,PermissionError):
        continue
print('sandbox_pid=%s'%pid)
print('sandbox_pid_present=%s'%Path('/proc',str(pid)).exists())
print('pid_namespace=%s'%ns)
print('remaining_visible_namespace_members=%d'%len(members))
assert not members and not Path('/proc',str(pid)).exists()
PY

printf '%s  sample.fw\n' "$expected" | sha256sum -c - >> "$O/run.status"
cat "$O/run.status"
exit "$arm_rc"
