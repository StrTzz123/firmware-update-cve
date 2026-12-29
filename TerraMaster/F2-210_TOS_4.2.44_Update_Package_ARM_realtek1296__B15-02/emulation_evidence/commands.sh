#!/usr/bin/env bash
# Remote Linux only. From the client:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-02/out/commands.sh'
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B15-02"
B=$PWD
W=$B/_work
S=$B/out
PY=$HOME/.conda/envs/iotverify/bin/python
test ! -L "$S"
sha256sum -c "$S/sample.sha256" "$S/deps.sha256"
# mkdir is an exclusive lock. Do not delete a pre-existing work directory.
mkdir "$W"
O=$S
if [[ -e "$S/console.log" || -e "$S/vm.json" ]]; then
    O=$(mktemp -d "$S/replay-$(date -u +%Y%m%dT%H%M%SZ)-XXXX")
fi
printf 'Output directory %s\n' "$O"
cleanup() {
    cd "$B"
    if pgrep -a qemu-system | grep -F "$W/" > "$O/pgrep-own.txt"; then
        echo "VM still running. Retaining its work directory." >&2
        return 1
    fi
    rm -rf -- "$W"
    {
        date -u
        echo 'pgrep -a qemu-system | grep -F "$W/"'
        echo '0 matches for this work directory'
        test ! -e "$W" && echo '_work removed'
        sha256sum -c "$S/sample.sha256"
    } > "$O/cleanup.log"
}
trap cleanup EXIT
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache
mkdir "$TMPDIR" "$XDG_CACHE_HOME" "$W/rootfs"
{ date -u; hostname; pwd; sha256sum sample.fw; file sample.fw; xz -lv sample.fw; } > "$O/input.txt"
xz -dc sample.fw > "$W/sample.tar"
tar --numeric-owner -tvf "$W/sample.tar" > "$W/tar.list"
tar -xf "$W/sample.tar" -C "$W/rootfs" --no-same-owner --no-same-permissions
(
    cat "$O/input.txt"
    cd "$W/rootfs"
    cat .kerneltype; echo; cat version; echo
    for f in sbin/init sbin/procd bin/busybox usr/sbin/nginx usr/sbin/php-fpm usr/bin/httpd install usr/sbin/php usr/bin/redis-server sbin/ubusd usr/sbin/desh; do
        file "$f"
        readelf -h "$f"
    done
    file usr/@appweb/www.bz2 mnt/bootdev/php7-all.tar tmp/firmware*.img
    echo '=== tar -tvf --numeric-owner ==='
    cat "$W/tar.list"
    for f in usr/@appweb/www.bz2 mnt/bootdev/php7-all.tar; do
        echo "=== $f (tar -tJf) ==="
        tar -tJf "$f"
    done
) > "$O/layout.txt" 2>&1

# The supplied probe exits 1 before opening its JSON file on UnsupportedArch.
rc=0
(cd "$HOME/IotAgentQemu" && "$PY" "$B/emu_boot_probe.py" --rootfs "$W/rootfs" \
    --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
if [[ ! -s "$O/boot.json" ]]; then
    "$PY" -m json.tool "$O/boot.log" >/dev/null && cp "$O/boot.log" "$O/boot.json"
fi
cat "$O/boot.log"
if ! grep -q '"UnsupportedArch"' "$O/boot.log"; then
    echo 'Probe outcome changed. See boot.log.'
    exit "$rc"
fi
# Original download in _work on Tsinghua (already cached below, no network on replay):
# base=https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images
# cd "$W"
# for f in SHA256SUMS netboot/debian-installer/arm64/linux netboot/debian-installer/arm64/initrd.gz; do
#     curl -q -fsSL --max-time 110 --retry 2 "$base/$f" -o "${f##*/}"
# done
# grep -E ' (\./)?netboot/debian-installer/arm64/(linux|initrd.gz)$' SHA256SUMS | sed -E 's@  (\./)?netboot/debian-installer/arm64/@  @' | sha256sum -c -
# sha256sum -c "$S/debian.sha256"
# mkdir di
# (cd di && gzip -dc ../initrd.gz | cpio -id --no-absolute-filenames '*/virtio_mmio.ko' '*/virtio_net.ko' '*/failover.ko' '*/net_failover.ko')
# tar -cf - linux di/lib/modules/*/kernel/drivers/net/{virtio_net,net_failover}.ko di/lib/modules/*/kernel/drivers/virtio/virtio_mmio.ko di/lib/modules/*/kernel/net/core/failover.ko | xz -2 > "$S/arm64.tar.xz"
# cd "$B"
tar --no-same-owner -xJf "$S/arm64.tar.xz" -C "$W"
(cd "$W" && sha256sum -c "$S/arm64.sha256") > "$O/deps-check.log"
"$PY" "$S/mkinitramfs.py" > "$O/build.log" 2>&1
# One system VM. run_vm.py logs the exact QEMU argv, checks listeners, sends GETs,
# then terminates and waits for its own child in finally.
"$PY" "$S/run_vm.py" "$O" > "$O/run.log" 2>&1
cat "$O/vm.json"
grep -q '=== B15 observation finished ===' "$O/console.log"
for page in http https complete wizard; do grep -aq '^HTTP/1.1 200 ' "$O/$page.raw"; done
grep -aq '^HTTP/1.1 302 ' "$O/enter.raw"
grep -aiq '^Location: /wizard/' "$O/enter.raw"
grep -aq '<title>Initialization</title>' "$O/wizard.raw"
