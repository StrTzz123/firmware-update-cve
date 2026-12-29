#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-13/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Barix/Exstreamer_Streaming_Client_Firmware_3.22__B09-13/_work/lab"
base=$PWD
scripts=$base/out
umask 077
export LC_ALL=C
out=$scripts/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$
export B09_REPLAY="$out" 
work=$base/_work
kit=$work/streaming_client_kit_v322_20220308
rescue=$kit/update_rescue
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$work" XDG_CACHE_HOME="$work/.cache" LC_ALL=C
mkdir "$out"
printf 'Replay directory %s\n' "$out"
exec 9<"$scripts/commands.sh"
flock -n 9 || exit 2
bash "$scripts/check_qemu.sh" > "$out/before.txt"
sha256sum -c "$scripts/sample.sha256"
mkdir "$work"  # Do not remove a pre-existing work tree.
finish() {
    previous=$?
    cd "$base"
    trap - EXIT
    if ! bash "$scripts/check_qemu.sh" > "$out/pgrep.txt"; then
        cat "$out/pgrep.txt"
        exit 3
    fi
    rm -rf -- "$base/_work"
    sha256sum -c "$scripts/sample.sha256" > "$out/hash-after.txt"
    test ! -e "$base/_work"
    cat "$out/pgrep.txt" "$out/hash-after.txt"
    exit "$previous"
}
trap finish EXIT
bash "$scripts/env.sh" > "$out/environment.txt" 2>&1
cat "$base/emu_boot_probe.py" >/dev/null
unzip -q sample.fw -d "$work"
(
    date -u; pwd; sha256sum sample.fw emu_boot_probe.py
    file sample.fw
    unzip -l sample.fw
    cd "$kit"
    head -22 _readme1st.txt
    find . -type f -print0 | sort -z | xargs -0 file
    echo '== device components and host ELF tools =='
    for f in update_rescue/{stream.rom,rupdate.rom,UNIFULL.SPB,blserial.bin,compound.bin,fs.bin,sg.bin,bclio.bin,streamapp.cob} tools/*-static-linux-x86 update_rescue/linux_mac/load_lin; do
        echo "--- $f"; sha256sum "$f"; file "$f"; readelf -h "$f" || :
    done
    echo '== Header and 16-bit entry disassembly =='
    for f in update_rescue/{stream.rom,rupdate.rom,UNIFULL.SPB,blserial.bin}; do
        echo "--- $f"
        od -Ax -tx1z -N 64 "$f"; tail -c 32 "$f" | od -Ax -tx1z
        case "$f" in
          *SPB) entry=317;;
          *.rom) entry=42;;
          *) entry=0;;
        esac
        objdump -m i8086 -D -b binary -M intel --start-address="$entry" --stop-address="$((entry+100))" "$f"
    done
    grep -inE 'DSTni|LX chip' versionhistory/{unifull,stream}_version.txt || :
    strings -a -t x update_rescue/UNIFULL.SPB | grep -i 'LAN-DSTni' || :
    tail -1 update_rescue/linux_mac/gen.sh
) >"$out/layout.txt" 2>&1
"$HOME/.conda/envs/iotverify/bin/python" "$base/emu_boot_probe.py" --help >"$out/help.txt" 2>&1
# No Linux filesystem. Pass the whole unpacked kit as the top-level candidate.
rc=0
(cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$base/emu_boot_probe.py" --rootfs "$kit" --probe "GET /" --json "$out/boot.json") >"$out/boot.log" 2>&1 || rc=$?
echo "$rc" >"$out/boot.exit"
# Early returns in this tool print JSON to stdout only.
if [ ! -s "$out/boot.json" ] && python -m json.tool "$out/boot.log" >/dev/null 2>&1; then
    cp "$out/boot.log" "$out/boot.json"
fi
python "$scripts/manifest.py" >"$out/manifest.txt"
cat "$out/manifest.txt" >>"$out/layout.txt"
# Prior runs used these cases sequentially. The interrupted, invalid-port test
# is excluded from replays. Each case has its complete CLI in <case>/qemu.cmd.
cases=(stream-chain rupdate-pic)
case "$#" in
    0) ;;
    1) case "$1" in
        web) cases=(stream-chain) ;;
        history) cases=(reset serial spb stream rupdate ram stream-gpio rupdate-gpio ram-gpio
            ram-io rupdate-io stream-io rupdate-kit stream-kit ram-kit
            rupdate-net rupdate-lan stream-lan rupdate-dma stream-dma
            stream-pic rupdate-pic stream-flash stream-web stream-final
            ram-cold ram-released ram-alias stream-chain) ;;
        *) echo 'Supported modes are web, history, or no argument.' >&2; exit 2 ;;
    esac ;;
    *) exit 2 ;;
esac
for mode in "${cases[@]}"; do
    timeout -k 8s 65s python "$scripts/qemu_run.py" "$mode" 2>&1 | tee -a "$out/run.log"
    python "$scripts/decode_tb.py" "$out/$mode"
done
python "$scripts/collect.py" "$out"
