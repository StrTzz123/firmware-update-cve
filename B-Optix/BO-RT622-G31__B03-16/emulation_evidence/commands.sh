#!/usr/bin/env bash
# Run via ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-16/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B03-16"
D=$PWD
O=$D/out
W=$D/_work
R=$W/rootfs
PY=$HOME/.conda/envs/iotverify/bin/python
IMG=$W/sysupgrade-bo-rt622-g31
umask 077
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config GOCACHE=$W/go-cache GOPATH=$W/go GOENV=off HISTFILE=/dev/null
export TMP=$TMPDIR TEMP=$TMPDIR
ulimit -c 0
prepare(){
    mkdir "$W"
    trap verify_and_clean EXIT
    mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
    { date -Iseconds; hostname; pwd; "$PY" --version; qemu-system-aarch64 --version; pgrep -a qemu-system | awk -v root="$D/" 'index($0,root){print} END{print NR,"QEMU processes total"}' || :; } > "$O/before.txt"
    sha256sum sample.fw > "$O/sample.sha256"
    sha256sum emu_boot_probe.py > "$O/tool.sha256"
    (cd "$HOME/IotAgentQemu" && "$PY" "$D/emu_boot_probe.py" --help) >"$O/boot.help.txt" 2>&1
    tar -tvf sample.fw > "$O/archive.txt"
    tar --no-same-owner --no-same-permissions -xf sample.fw -C "$W" sysupgrade-bo-rt622-g31/{CONTROL,kernel,root}
    { cat "$O/sample.sha256"; file sample.fw; cat "$O/archive.txt"; file "$IMG"/*; cat "$IMG/CONTROL"; echo; sha256sum "$IMG"/*; unsquashfs -s "$IMG/root" 2>&1; } > "$O/layout.txt"
    unsquashfs -s "$IMG/root" >"$O/superblock.log" 2>&1
    extract_root
}
get_debian(){
    local url=https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images
    cd "$W"
    for f in linux initrd.gz; do
        curl -q --fail --location --show-error --retry 2 --max-time 150 "$url/netboot/debian-installer/arm64/$f" -o "$f" 
    done
    sha256sum -c "$O/debian.sha256"
    file linux initrd.gz
    cd "$D"
}
extract_root(){
    local rv=0
    (umask 000; unsquashfs -no-progress -processors 2 -d "$R" "$IMG/root") > "$O/unpack.log" 2>&1 || rv=$?
    echo "unsquashfs exit=$rv" >> "$O/unpack.log"
    if [ "$rv" -ne 0 ]; then
        [ "$rv" -eq 2 ] && grep -q 'dev/console' "$O/unpack.log" || return "$rv"
    fi
}
layout()(
    {
        cd "$R"
        echo '--- release ---'
        cat etc/openwrt_release
        echo '--- executables ---'
        for f in sbin/init sbin/procd bin/busybox sbin/ubusd sbin/rpcd sbin/netifd usr/sbin/uhttpd sbin/fwupdated sbin/sysupgrade www/cgi-bin/luci; do
            if [ -f "$f" ] && [ ! -L "$f" ]; then
                file "$f"
                if file -b "$f" | grep -q '^ELF'; then readelf -h "$f"; fi
            fi
        done
        echo '--- SquashFS complete numeric listing from source (includes device nodes) ---'
        unsquashfs -lln "$IMG/root"
    } >>"$O/layout.txt" 2>&1
)
probe(){
    local rv=0
    (cd "$HOME/IotAgentQemu" && "$PY" "$D/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1) || rv=$?
    echo "$rv" > "$O/boot.exit"
    # The original early return prints JSON to stdout without opening --json.
    if [ ! -s "$O/boot.json" ] && "$PY" -m json.tool "$O/boot.log" >/dev/null; then
        cp "$O/boot.log" "$O/boot.json"
    fi
}
stock(){
    "$PY" "$O/fit.py" > "$O/fit.log" 2>&1
    "$PY" "$O/pack.py" stock > "$O/pack.stock.log"
    local rv=0
    timeout -k 5 22 qemu-system-aarch64 -M virt -cpu cortex-a53 -m 1024 -smp 2 -accel tcg -nodefaults -no-reboot -display none -monitor none -nic none -kernel "$W/stock.Image" -initrd "$W/stock.cpio" -append "earlycon=pl011,0x09000000 console=ttyAMA0,115200 keep_bootcon loglevel=8 rdinit=/sbin/init panic=-1" -serial "file:$O/console.stock.log" -pidfile "$W/stock.pid" > "$O/qemu.stock.log" 2>&1 || rv=$?
    echo "$rv" > "$O/stock.exit"
}
modules(){
    cd "$W"
    sha256sum -c "$O/debian.sha256" > "$O/debian.check"
    mkdir -p di
    cd di
    gzip -dc ../initrd.gz | cpio -id --no-absolute-filenames --no-preserve-owner 'lib/modules/*/*.ko' 2>"$O/modules.log"
    cd "$D"
}
build_virt(){
    "$PY" "$O/pack.py" virt >"$O/pack.virt.log"
    qemu-system-aarch64 -M "virt,dumpdtb=$W/virt.dtb" -cpu cortex-a53 -smp 2 -m 1024 -accel tcg -nodefaults -no-reboot -display none -monitor none -nic none -kernel "$W/linux" -initrd "$W/virt.cpio" -serial null >"$O/dtb.log" 2>&1
    "$PY" "$O/fit.py" patch >>"$O/dtb.log" 2>&1
}
run_guest(){
    "$PY" "$O/run_vm.py" "$@" >"$O/run.$1.log" 2>&1
}

save_inputs(){
    sha256sum "$W"/{linux,initrd.gz,stock.Image,stock.cpio,virt.cpio,board.dtb} "$R"/{sbin/init,sbin/procd,sbin/fwupdated,usr/sbin/uhttpd,www/index.html,www/cgi-bin/luci} > "$O/inputs.sha256"
}
verify_and_clean(){
    cd "$D"
    local live
    live=$(pgrep -a qemu-system || :)
    {
        date -Iseconds
        echo '$ pgrep -a qemu-system (only lines for this run shown)'
        printf '%s\n' "$live" | awk -v root="$D/" 'index($0,root){print; ours++} NF{all++} END{printf "matching this run=%d, unrelated=%d\n",ours,all-ours}'
    } > "$O/cleanup.txt"
    if [[ "$live" == *"$D/"* ]]; then
        echo 'run still active, refusing to remove the work directory' >&2
        return 1
    fi
    if [[ "$W" == "$D/_work" && -d "$W" && ! -L "$W" ]]; then
        rm -rf -- "$W"
    fi
    test ! -e "$W"
    echo '_work absent' >> "$O/cleanup.txt"
    sha256sum -c "$O/sample.sha256" >> "$O/cleanup.txt"
    cat "$O/cleanup.txt"
}
main(){
    # Each replay writes a new result directory. Preserve the original evidence.
    sha256sum -c "$D/out/sample.sha256"
    sha256sum -c "$D/out/tool.sha256"
    if [[ -e "$W" || -L "$W" ]]; then echo '_work exists, refusing to overwrite' >&2; return 1; fi
    O=$(mktemp -d "$D/out/replay-XXXXXXXX")
    echo "Output $O"
    cp "$D"/out/{debian.sha256,fit.py,pack.py,guest-init.sh,guest-observe.sh,run_vm.py,summarize.py,kernel_config.py,check.py} "$O/"
    prepare
    layout
    probe
    stock
    "$PY" "$O/kernel_config.py"
    get_debian > "$O/download.log" 2>&1
    modules
    build_virt
    save_inputs
    run_guest lan
    "$PY" "$O/summarize.py" lan
    "$PY" "$O/check.py" > "$O/verify.txt" 2>&1
}
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main
fi
