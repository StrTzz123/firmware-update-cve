#!/usr/bin/env bash
# Sourced by commands.sh --build. Use the recorded final configuration.
(
cd "$W"
FLEX=flex_2.6.4-8.2_amd64.deb
CROSS=binutils-arm-linux-gnueabi_2.40-2_amd64.deb
LIB=libbinutils_2.40-2_amd64.deb
fetch_dependency() {
    curl -q -fSsL --connect-timeout 12 --retry 2 --max-time 300 "$1/$2" -o "$2"
}
fetch_dependency https://cdn.kernel.org/pub/linux/kernel/v6.x linux-6.6.90.tar.xz
fetch_dependency https://deb.debian.org/debian/pool/main/f/flex "$FLEX"
for pkg in "$CROSS" "$LIB"; do
    fetch_dependency https://deb.debian.org/debian/pool/main/b/binutils "$pkg"
done
sha256sum -c "$BASE/deps.sha256"
for pkg in "$FLEX" "$CROSS" "$LIB"; do
    dpkg-deb -x "$pkg" "$W/tools"
done
# Extract the same build subset, including tools/include/tools for sorttable.
"$P" - <<'PY'
import tarfile,os,concurrent.futures as cf
from pathlib import Path
from collections import deque
def emit(f,data,mode):
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_bytes(data)
    if mode & 0o111: f.chmod(0o700)
futures=deque()
with tarfile.open('linux-6.6.90.tar.xz','r|xz',bufsize=1048576) as src, cf.ThreadPoolExecutor(max_workers=16) as pool:
    for m in src:
        if not m.isfile(): continue
        f=Path(m.name)
        assert f.parts[0]=='linux-6.6.90' and '..' not in f.parts
        p='/'.join(f.parts[1:])
        if p.startswith('tools/include/tools/'): pass
        elif f.name.startswith(('Makefile','Kconfig','Kbuild')): pass
        elif p.startswith(('arch/arm/boot/dts/','Documentation/','rust/','tools/','samples/','sound/','drivers/gpu/','drivers/media/','drivers/net/wireless/','drivers/net/ethernet/','drivers/scsi/','drivers/staging/','drivers/infiniband/','drivers/accel/','drivers/usb/')): continue
        elif p.startswith('arch/') and not p.startswith('arch/arm/'): continue
        futures.append(pool.submit(emit,f,src.extractfile(m).read(),m.mode))
        if len(futures)>512: futures.popleft().result()
    for future in futures: future.result()
PY

cd "$W/linux-6.6.90"
export PATH="$W/tools/usr/bin:$PATH"
export LD_LIBRARY_PATH="$W/tools/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
arm_build() {
    make ARCH=arm LLVM=1 CROSS_COMPILE=arm-linux-gnueabi- LD=arm-linux-gnueabi-ld OBJCOPY=arm-linux-gnueabi-objcopy "$@"
}
cp "$BASE/arm-virt-be8.config" .config
arm_build olddefconfig > "$O/configure.log" 2>&1
cp .config "$O/arm-virt-be8.config"
grep -q '^CONFIG_CPU_ENDIAN_BE8=y' .config
grep -q '^CONFIG_COMPAT_32BIT_TIME=y' .config
arm_build -j16 Image > "$O/build.log" 2>&1 || { tail -32 "$O/build.log"; exit 1; }
file vmlinux; readelf -h vmlinux; sha256sum arch/arm/boot/Image
cd "$D"
"$P" - "$W" <<'PY'
import zlib,sys,struct
from pathlib import Path
w=Path(sys.argv[1])
data=(w/'linux-6.6.90/arch/arm/boot/Image').read_bytes()
def header(crc):
    return struct.pack('>7I4B32s',0x27051956,crc,0,len(data),0x40008000,0x40008000,zlib.crc32(data),5,2,2,0,b'Linux-6.6.90 ARM BE8 virt')
(w/'virt.uImage').write_bytes(header(zlib.crc32(header(0)))+data)
PY
cd "$W/linux-6.6.90"
{
    date -Is
    clang --version
    arm-linux-gnueabi-ld --version 
    file vmlinux
    readelf -h vmlinux
    sha256sum arch/arm/boot/Image "$W"/virt.uImage "$W/root.cpio"
} > "$O/built-kernel.txt"
cp "$W/virt.uImage" "$O/virt-be8.uImage"
)
