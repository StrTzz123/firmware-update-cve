#!/usr/bin/env bash
# Tsinghua only. Run from a terminal with
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-24/out/commands.sh'
# The successful run used out/ directly. Replays create a separate result directory.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B16-24
umask 077
B=$PWD
W=$B/_work
O=$B/out/replay-$(date +%Y%m%dT%H%M%S)-$$
export B16_OUT="$O"
R=$W/rootfs
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$W/cache/go-build" GOPATH="$W/go" GOTELEMETRY=off XDG_CONFIG_HOME="$W/home/.config" XDG_DATA_HOME="$W/home/.local/share" 
export LC_ALL=C
KDIR="$HOME/datasets/kernels/arm_virt"
K="$KDIR/vmlinuz-6.1.0-50-armmp"

sha256sum -c out/sample.sha256
test ! -L "$B/out"
mkdir "$O"
echo "Replay output: $O"
mkdir "$W"  # never reuse or remove a pre-existing work tree
cleanup_on_error() {
    if [ -d "$W" ] && ! pgrep -a qemu-system | grep -F -- "$W/" >/dev/null; then
        rm -rf -- "$W"
    fi
}
trap cleanup_on_error EXIT
mkdir -p "$W"/{tmp,cache,home}
sha256sum sample.fw > "$O/sample.sha256"
HOME="$W/home" binwalk sample.fw >"$O/binwalk.log" 2>&1
7z l -slt sample.fw >"$O/7z-list.txt"
seven=0
7z x -o"$R" -y sample.fw >"$O/extract.log" 2>&1 || seven=$?
if (( seven > 1 )); then exit "$seven"; fi
# 7z stores CramFS symlinks as plain text and drops executable bits here.
python - <<'PY'
import os,pathlib,stat
root=pathlib.Path('_work/rootfs')
entries=(pathlib.Path(os.environ['B16_OUT'])/'7z-list.txt').read_text().split('----------\n',1)[1].strip().split('\n\n')
modes={stat.filemode(stat.S_IFREG|i)[1:]:i for i in range(512)}
entries=[v for v in entries if v.startswith('Path = ')]
assert len(entries)==862
for part in entries:
    e=dict(line.split(' = ',1) for line in part.splitlines() if ' = ' in line)
    p=root/e['Path']
    if p.is_symlink() and e['Mode'].startswith('l'):continue
    assert p.resolve().is_relative_to(root.resolve()) and not p.is_symlink()
    mode=e['Mode']
    if mode.startswith('l'):
        t=p.read_text()
        p.unlink()
        p.symlink_to(t)
    else:
        p.chmod(modes[mode[1:]])
print(len(entries),'entries restored')
PY
{
    cat "$O"/sample.sha256
    file sample.fw
    cat "$O"/binwalk.log
    head -n 9 "$R/bin/version.json"
    (cd "$R"; find . -printf '%M %10s %p %l\n' | sort -k3)
    (cd "$R"; file bin/* httpd/cgi-bin/*.cgi lib/* drv/*.ko)
    for f in bin/{mini_httpd,monitor,prepare-fs,desktop,upgrade,bas_upd,dnake_nvs,dnake_talk,dnake_media} httpd/cgi-bin/{main,menu}.cgi; do
        echo "---- $f ----"
        file "$R/$f"
        readelf -h "$R/$f"
        readelf -l "$R/$f" | grep -E 'interpreter|INTERP' || :
        readelf -d "$R/$f" | grep -E 'NEEDED|RPATH|RUNPATH' || :
    done
} >"$O"/layout.txt 2>&1
cp "$R/bin/init.rc" "$O/init.rc.orig"

# emu_boot_probe.py exits before --json on NoWebDaemon. Keep original stdout and stderr.
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B16-24/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O"/boot.json > "$O"/boot.log 2>&1) || rc=$?
echo "$rc" >"$O"/boot.exit
if [ ! -s "$O"/boot.json ]; then
    python -m json.tool "$O"/boot.log >"$W/boot-copy.json" && cp "$W/boot-copy.json" "$O"/boot.json
fi
pgrep -a qemu-system | grep -F -- "$W/" >"$O/pgrep-after-harness.txt" || :

cat "$O/boot.log"
test ! -s "$O/pgrep-after-harness.txt"
# Downloads stay in _work. No installation on the host.
download_file() { curl -q --fail --location --show-error --silent --connect-timeout 12 --max-time 190 --retry 1 "$1" -o "$2"; }
download_file 'https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armhf.deb' "$W/busybox.deb"
echo "2f68dbeaebeda49f3cde34ac421d5add85fb1c837ff7c4a4971945340d9d66ff  $W/busybox.deb" | sha256sum -c -
dpkg-deb -x "$W/busybox.deb" "$W/deb"
python out/fetch_android.py >"$O/download-ranges.log" 2>&1
echo "ca7440cade53d829a8cace857cfad9afaa174c286d1b7a5d139e73cfcfde45d7  $W/android19.zip" | sha256sum -c -
unzip -p "$W/android19.zip" armeabi-v7a/system.img >"$W/system.img"
mkdir -p "$W"/bionic/{bin,lib}
{
for f in bin/linker bin/logwrapper lib/{libc,libdl,libstdc++,libm,libz,liblog,libtinyalsa,libutils,libcutils,libbinder,libhardware,libgccdemangle,libcorkscrew,libstlport}.so; do
   echo "dump /$f $W/bionic/$f"
done
} >"$W/extract-runtime"
{
/usr/sbin/debugfs -f "$W/extract-runtime" "$W/system.img"
test -s "$W/bionic/bin/linker"
chmod 755 "$W"/bionic/bin/* "$W"/bionic/lib/*
sha256sum "$W/android19.zip" "$W/system.img" "$W"/bionic/{bin,lib}/*
for f in "$W"/bionic/{bin,lib}/*; do file "$f"; readelf -d "$f" | grep NEEDED || :; done
} >"$O"/android-runtime.log 2>&1
mkdir -p "$W/bionic/usr/share/zoneinfo"
/usr/sbin/debugfs -R "dump /usr/share/zoneinfo/tzdata $W/bionic/usr/share/zoneinfo/tzdata" "$W/system.img" >>"$O"/android-runtime.log 2>&1
chmod 644 "$W/bionic/usr/share/zoneinfo/tzdata"
sha256sum "$W/bionic/usr/share/zoneinfo/tzdata" >>"$O"/android-runtime.log

# The two diagnostic attempts are archived separately. Replay the corrected configuration once.
python out/build_initramfs.py >"$O"/initramfs.log 2>&1
sha256sum "$W/guest.cpio.gz" >>"$O"/initramfs.log
python -u out/run_vm.py >"$O"/vm-run.log 2>&1
python out/ports.py >"$O/ports.tsv"
python out/check_http.py >"$O/body-checks.txt"
cat "$O/vm-run.log"
{
    date -Is
    sha256sum -c out/sample.sha256
    echo 'pgrep -a qemu-system (filtered to this directory, omitting other jobs)'
    current="$(pgrep -a qemu-system || :)"
    if printf '%s\n' "$current" | grep -F -- "$B/_work/"; then
        echo 'Unexpected active QEMU under this work directory'
        exit 1
    fi
    echo 'No matching QEMU processes.'
    for log in "$O"/attempt-*/vm.json "$O"/vm.json; do
        if [ -f "$log" ]; then
            pid=$(python -c 'import sys,json; print(json.load(open(sys.argv[1]))["pid"])' "$log")
            if printf '%s\n' "$current" | grep -q "^$pid "; then echo "check PID $pid"; exit 1; fi
            echo "PID $pid absent from pgrep -a qemu-system"
        fi
    done
    rm -rf -- "$B/_work"
    test ! -e "$B/_work"
    echo '_work removed'
} > "$O/cleanup.log" 2>&1

trap - EXIT
cat "$O/cleanup.log"
