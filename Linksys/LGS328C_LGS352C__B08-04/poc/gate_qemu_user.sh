#!/bin/bash
# B08-04 PoC, level 2 (qemu-user): run the vendor upgrade gate on host-built images.
#
# The device checks an uploaded file with exactly this command line
# (bin/Mercury.snos .rodata 0x026297fc, used by SNUpgradeFileCheck 0x1bcb930):
#     CreateImage -g '07600001' -d '/tmp/upgrade/<file>' -o /tmp/upgrade 2> /dev/null
# An exit code other than 0 makes SNUpgradeFileCheck retry once with another magic
# value and then give up; exit code 0 means the container was decapsulated.
#
# usage: gate_qemu_user.sh <rootfs_dir> <image_dir> <out_dir>
#   <image_dir> must hold the vendor image as orig.imag and the forge.py output.
set -u
ROOTFS=$(cd "$1" && pwd)
IMGS=$(cd "$2" && pwd)
OUT=$(mkdir -p "$3" && cd "$3" && pwd)
CI="$ROOTFS/bin/CreateImage"
# CreateImage sprintf()s "<-o dir>/BKS-RTL93xx.image" into a 128-byte stack buffer
# (decapsulate, 0x403058): with an output path of 110 characters or more it overwrites its
# saved frame pointer and dies with SIGSEGV after writing the files. The device passes
# /tmp/upgrade, so every case below runs in its own directory with "-o ." as well.
mkdir -p "$OUT"
echo "# host: $(uname -m), $(qemu-mips --version | head -1)"
echo "# vendor tool: bin/CreateImage, sha256 $(sha256sum "$CI" | cut -d' ' -f1)"
echo

run() { # label magic image
    local label=$1 magic=$2 img=$3 dir rc
    dir="$OUT/$label"
    mkdir -p "$dir"
    echo "### case $label: qemu-mips -L <rootfs> bin/CreateImage -g $magic -d $img -o <out>"
    (cd "$dir" && timeout 300 qemu-mips -L "$ROOTFS" "$CI" -g "$magic" -d "$IMGS/$img" -o . \
        >stdout.txt 2>stderr.txt)
    rc=$?
    echo "    exit code: $rc"
    if [ -s "$dir/stdout.txt" ]; then
        sed 's/^/    stdout: /' "$dir/stdout.txt" | tr -d '\r'
    else
        echo "    stdout: (empty)"
    fi
    if [ -s "$dir/stderr.txt" ]; then
        sed 's/^/    stderr: /' "$dir/stderr.txt" | tr -d '\r'
    fi
    echo "    output directory: $(cd "$dir" && ls | command grep -v -E '^(stdout|stderr)\.txt$' | tr '\n' ' ')"
    if [ -f "$dir/file_info.txt" ]; then
        tr -d '\r' <"$dir/file_info.txt" | sed 's/^/    file_info.txt: /'
    fi
    echo
}

run A_vendor__g_07600001      07600001 orig.imag
run B_stale_crc__g_07600001   07600001 tampered_stale_crc.imag
run C_forged__g_07600001      07600001 tampered.imag
run D_wrongmagic__g_07600001  07600001 wrongmagic.imag
run E_wrongmagic__g_07600002  07600002 wrongmagic.imag
run F_vendor__g_07600002      07600002 orig.imag
echo "### accepted containers decapsulated by the vendor tool:"
for d in "$OUT"/A_vendor__g_07600001 "$OUT"/C_forged__g_07600001; do
    echo "$(sha256sum "$d/BKS-RTL93xx.image" | cut -c1-64)  $(basename "$d")/BKS-RTL93xx.image"
done
