#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua
# cd ~/lab_runs/B10-03 && bash out/commands.sh
# Execute on Tsinghua. Replay in a fresh subdirectory so the original evidence stays intact.
# The actual run used B=$HOME/lab_runs/B10-03. All VM arguments are also in out/ppc/*/cmd.txt.
set -eu
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-03"
LAB=$PWD
test -f sample.fw
test -f emu_boot_probe.py
exec 9>>"$LAB/out/.ppc-run.lock"
flock -n 9 || { echo 'A B10-03 replay is active' >&2; exit 1; }
if pgrep -a qemu-system | grep -q B10-03; then echo 'A B10-03 VM is active' >&2; exit 1; fi
mkdir -p out/replays
B=$(mktemp -d "$LAB/out/replays/ppc.XXXXXXXX")
cd "$B"
echo "Replay directory $B"
ln -s "$LAB/sample.fw" sample.fw
ln -s "$LAB/emu_boot_probe.py" emu_boot_probe.py
mkdir -p out/ppc
cp "$LAB"/out/ppc/{unpack.py,layout.sh,disasm.py,build.py,run.py,guestlogs.py,report.py} out/ppc/
O=$B/out
W=$B/_work/ppc
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_RUNTIME_DIR=$W/run
export PYTHONNOUSERSITE=1
PY=$HOME/.conda/envs/iotverify/bin/python
ulimit -c 0
clean_scratch() {
    if ! pgrep -a qemu-system | grep -q B10-03; then
        rm -rf -- "$B/_work"
    fi
}
trap clean_scratch EXIT
mkdir -p "$W"/{tmp,cache,config,run,qemu/dtb,zip} "$O/ppc"
cp /usr/share/qemu/{canyonlands,bamboo}.dtb "$W/qemu/dtb/"
sha256sum sample.fw > out/sample.sha256
echo '1c25b33d4e59dfd82cfde2378a2a53018ddc81504277776dfee0ecbc83e33811  sample.fw' | sha256sum -c -
(date -u; uname -sm; "$PY" -V; "$PY" -c 'import capstone; print("Capstone",capstone.__version__)'; qemu-system-ppc --version; qemu-system-ppc -M help; sha256sum "$W"/qemu/dtb/*; "$PY" emu_boot_probe.py --help) > out/ppc/environment.txt 2>&1
7z l sample.fw > out/archive.txt
7z x -o"$W/zip" sample.fw > out/extract.log 2>&1
"$PY" out/ppc/unpack.py > "$W/manifest"
bash out/ppc/layout.sh > out/layout.txt 2>&1
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-03/emu_boot_probe.py --rootfs "$W/romfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > out/boot.exit
if [ "$rc" != 0 ]; then
    "$PY" -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d,ensure_ascii=False,indent=2))' < out/boot.log > out/boot.json
fi
cat out/boot.log

# The probe returns before writing --json on UnsupportedArch. boot.log is the raw transcript.
# The JSON copy is parsed from its stdout on this early exit.
grep -q '"UnsupportedArch"' out/boot.json || { echo 'Probe outcome changed, inspect boot.log'; exit 1; }
{
    echo "Firmware and machine checks"
    sha256sum sample.fw "$W"/rom/vx-{main,small}.raw "$W"/rom/rom-*.bin /usr/share/qemu/u-boot-sam460.bin
    echo "Last instruction, built-in U-Boot then sample ROM"
    for x in /usr/share/qemu/u-boot-sam460.bin "$W"/rom/rom-fff00000.bin; do
        echo "$x"; tail -c 4 "$x" | od -tx1
    done
    echo 'Reset and early TLB initialisation, ROM mirrored at 0xfff80000'
    "$PY" out/ppc/disasm.py rom-fff00000.bin fff80000 fffffffc+4 fffff800+230
    echo 'Disassembly for boot and DSI diagnosis in main image (base 0x10000)'
    "$PY" out/ppc/disasm.py vx-main.raw 10000 1031c+ec 10408+54 11520+50 13dd354+134 1704858+20 19880+18 14850+88 18a6998+30 19396b4+34 19965f4+30
    echo 'CPU speed selector from the image, not serial output'
"$PY" - <<'PY'
from pathlib import Path
import struct
d=Path('_work/ppc/rom/vx-main.raw').read_bytes()
for x in range(4,29,4):
    va=0x215abac
    dest=va+struct.unpack_from('>i',d,va-0x10000+(x-4)*4)[0]
    print(f'code {x:#x}: branch {dest:#x}, immediate {int.from_bytes(d[dest-65536+2:dest-65536+4],"big")}')
print('String at VA 0x2b252f8',d[0x2b152f8:0x2b152f8+90].split(b'\0')[0])
PY
    echo 'Selected static network driver references only'
    strings -a "$W"/rom/vx-main.raw | grep -E '^(gei82543EndStart|tNetTask$)' |head -5
    qemu-system-ppc -cpu help |grep -E '  (440|460)'
    file "$W"/rom/component-*.bin
} > out/ppc/diagnostics.txt 2>&1
"$PY" out/ppc/run.py cold sam460ex 40 1G rom
cat "$W"/rom/rom-fff00000.bin "$W"/rom/rom-fff00000.bin > "$W"/mirror.bin
"$PY" out/ppc/run.py flash sam460ex 4 1G flash
cp "$W"/rom/rom-fff00000.bin "$W/qemu/u-boot-sam460.bin"
cp "$W"/rom/rom-fff00000.bin "$W/qemu/u-boot-sam460-20100605.bin"
"$PY" out/ppc/run.py override sam460ex 4 1G default
"$PY" out/ppc/build.py > out/ppc/mapping.txt
ppc_boot() {
    local name=$1 image=$2 mapping=$3 board=$4 duration=$5
    shift 5
    local opts=()
    if [ "$image" != bootrom ]; then
        opts+=(-device "loader,file=$W/rom/vx-$image.raw,addr=0x08000000,force-raw=on")
    fi
    if [ "$mapping" != plain ]; then
        opts+=(-device "loader,file=$W/rom/flash-f8000000.bin,addr=0x78000000,force-raw=on"
               -device "loader,file=$W/rom/rom-ffe80000.bin,addr=0x7fe80000,force-raw=on"
               -device "loader,file=$W/mirror.bin,addr=0x7ff00000,force-raw=on")
    fi
    "$PY" out/ppc/run.py "$name" "$board" "$duration" 2G "$image-$mapping" "${opts[@]}" "$@"
}
ppc_boot basic main plain sam460ex 2
ppc_boot tables main table sam460ex 4
ppc_boot ram main shadow sam460ex 5
ppc_boot mini small table sam460ex 6
ppc_boot rommap bootrom table sam460ex 6
ppc_boot miniram small shadow sam460ex 6
ppc_boot bamboo main plain bamboo 1
"$PY" out/ppc/run.py bamboo1 bamboo 2 1G main-plain -device "loader,file=$W/rom/vx-main.raw,addr=0x08000000,force-raw=on"
clk=(-device loader,addr=0x5f4000e0,data=0xc,data-len=4,data-be=off)
ppc_boot clock main shadow sam460ex 8 "${clk[@]}"
ppc_boot miniclock small shadow sam460ex 8 "${clk[@]}"
ram_params() {
    clk=(-device loader,addr=0x5f4000e0,data=0xc,data-len=4,data-be=off)
    memcfg=(-device "loader,addr=0x6000000c,data=$1,data-len=4,data-be=on" -device "loader,addr=0x60000014,data=$1,data-len=4,data-be=on")
}
ram_params 0x20000000
ppc_boot dram main shadow sam460ex 9 "${clk[@]}" "${memcfg[@]}"
ppc_boot minidram small shadow sam460ex 6 "${clk[@]}" "${memcfg[@]}"
ram_params 0x40000000
ppc_boot dram1g main shadow sam460ex 10 "${clk[@]}" "${memcfg[@]}"
boot_params() {
    clk=(-device loader,addr=0x5f4000e0,data=0xc,data-len=4,data-be=off)
    memcfg=(-device "loader,addr=0x6000000c,data=$1,data-len=4,data-be=off" -device "loader,addr=0x60000014,data=$1,data-len=4,data-be=off")
    dbg=(-d in_asm,int,invalid_mem,guest_errors,unimp)
}
boot_params 0x20
ppc_boot mem512 main shadow sam460ex 10 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot min512 small shadow sam460ex 6 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot remap main sdram sam460ex 8 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot board main board sam460ex 12 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot miniboard small board sam460ex 9 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot observe main board sam460ex 75 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot observe-lan main pci sam460ex 36 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
ppc_boot cpu440 main board sam460ex 7 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}" -cpu 440epx
boot_params 0x40
ppc_boot ram1g main board sam460ex 12 "${clk[@]}" "${memcfg[@]}" "${dbg[@]}"
boot_params 0x20
ppc_boot observe-step main board sam460ex 32 "${clk[@]}" "${memcfg[@]}" -cpu 440ep -d int,guest_errors,invalid_mem,unimp
for case in observe observe-lan observe-step; do
    "$PY" out/ppc/guestlogs.py "$case" > "out/ppc/$case/memory-index.txt"
done
tcpdump -nn -tt -e -r out/ppc/observe-lan/frames.pcap > out/ppc/observe-lan/frames.txt 2>&1
"$PY" out/ppc/report.py
sha256sum -c out/sample.sha256
clean_scratch
trap - EXIT
{
    date -u
    echo 'pgrep -a qemu-system (only B10-03 matching lines and counts are retained)'
    processes=$(pgrep -a qemu-system || :)
    printf '%s\n' "$processes" | awk 'NF{n++} /B10-03/{print; mine++} END{printf "system-wide QEMU=%d, B10-03=%d\n",n,mine; if (mine) exit 1}'
    for f in out/ppc/*/pid; do
        case_dir=${f%/pid}
        echo "${case_dir##*/}: PID $(cat "$f") wait status $(cat "$case_dir/exit")"
    done
    port=$(cat out/ppc/observe-lan/host_port)
    echo "ss -H -lnt sport = $port after QEMU exit"
    ss -H -lnt sport = "$port"
    sha256sum -c out/sample.sha256
    test ! -e _work && echo '_work removed'
} > out/cleanup.txt
cat out/cleanup.txt
