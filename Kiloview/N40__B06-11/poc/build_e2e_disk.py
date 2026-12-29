#!/usr/bin/env python3
"""Build the emulated eMMC disk + emulation initramfs for the end-to-end QEMU run (B06-11).

<boot.tar.gz> and <rootfs.tar.gz> are the members of the decrypted firmware archive (see
unpack_firmware.py).  Everything on the disk is taken from the vendor image; the only added file is
the QEMU shim /emu-init inside the initramfs (its header explains why it is needed).

Emulated disk = MBR with p1 512M FAT16 "boot" / p2 1024M ext4 "root" (the vendor rootfs,
byte-for-byte as shipped) / p3 512M ext4 "data" / p4 512M ext4 "update" (empty, as on a fresh
device).  The real device uses the same partition order with larger sizes (update.sh PARTS_8G);
p1 also holds the label files that update.sh make_labels() leaves on a real device.
Host tools needed: mkfs.ext4, debugfs (e2fsprogs), tar.

usage: python3 -I build_e2e_disk.py <boot.tar.gz> <rootfs.tar.gz> <outdir>
writes <outdir>/{disk_base.img, p1.img, p2.img, p3.img, p4.img, zImage, system.dtb,
                  initramfs_emu.cpio.gz, emu-init, rootfs_dir/}
Copy disk_base.img (sparse) to disk.img before each run; the VM writes to it."""
import gzip, os, shutil, struct, subprocess, sys, tarfile, time

BOOT_TGZ, ROOTFS_TGZ, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
MiB, GiB, SS = 1 << 20, 1 << 30, 512
P = [("p1", 512 * MiB, 0x0E), ("p2", 1024 * MiB, 0x83), ("p3", 512 * MiB, 0x83), ("p4", 512 * MiB, 0x83)]
START = 2048
t0 = time.time()
def log(*a):
    print("[%5.1fs]" % (time.time() - t0), *a, flush=True)
def run(cmd, **kw):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if r.returncode:
        sys.exit("command failed (%d): %s\n%s" % (r.returncode, " ".join(cmd), r.stdout.decode(errors="replace")[-2000:]))
    return r.stdout.decode(errors="replace")

# ---------------------------------------------------------------- boot partition payload
bt = tarfile.open(BOOT_TGZ, "r:gz")
bm = {m.name.lstrip("./"): m for m in bt.getmembers() if m.isreg()}
boot_files = {n: bt.extractfile(bm[n]).read() for n in bm}
log("boot.tar.gz members:", {n: len(d) for n, d in boot_files.items()})
uImage = boot_files["uImage"]
assert struct.unpack_from(">I", uImage, 0)[0] == 0x27051956
open(os.path.join(OUT, "zImage"), "wb").write(uImage[64:])
pass
open(os.path.join(OUT, "system.dtb"), "wb").write(boot_files["system.dtb"])

# ---------------------------------------------------------------- emu-init shim + initramfs
SHIM = r"""#!/bin/sh
# emu-init -- emulation shim for QEMU, NOT vendor code. It is the only file added to the
# vendor initramfs. QEMU's Zynq GPIO controller returns 0 for unconnected input lines, whereas
# on the real board the recovery button (gpio952, BUTTON_reset in the vendor /init) is pulled
# high, i.e. "not pressed". With the raw QEMU value the vendor /init would always take its
# "recovery button held" branch (init:396-423) and never reach do_web_update().
# Bind-mount a file holding the inactive level over that one sysfs attribute, then exec the
# unmodified vendor /init.
mount -t proc proc /proc 2>/dev/null
mount -t sysfs sysfs /sys 2>/dev/null
[ -c /dev/console ] || mount -t devtmpfs devtmpfs /dev
echo 1 > /tmp/button_inactive
[ -e /sys/class/gpio/gpio952 ] || echo 952 > /sys/class/gpio/export 2>/dev/null
mount -o bind /tmp/button_inactive /sys/class/gpio/gpio952/value || echo "[emu-init] WARN: bind mount failed"
echo "[emu-init] recovery button gpio952 forced to inactive level; exec unmodified vendor /init" > /dev/console
exec /init
"""
ub = boot_files["rootfs.cpio.gz.u-boot"]
assert struct.unpack_from(">I", ub, 0)[0] == 0x27051956 and ub[32:64].rstrip(b"\0") == b"kiloview-initramfs"
cpio = gzip.decompress(ub[64:64 + struct.unpack_from(">I", ub, 12)[0]])
off = 0
while True:
    assert cpio[off:off + 6] == b"070701"
    f = [int(cpio[off + 6 + 8 * i:off + 14 + 8 * i], 16) for i in range(13)]
    namesize, filesize = f[11], f[6]
    if cpio[off + 110:off + 110 + namesize - 1] == b"TRAILER!!!":
        break
    off += ((110 + namesize + 3) & ~3) + ((filesize + 3) & ~3)
head, trailer = cpio[:off], cpio[off:]
def entry(name, data, mode=0o100644, nlink=1):
    nb = name.encode() + b"\0"
    h = b"070701" + b"".join(b"%08X" % v for v in (0, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(nb), 0))
    return h + nb + b"\0" * ((-len(h + nb)) % 4) + data + b"\0" * ((-len(data)) % 4)
with open(os.path.join(OUT, "initramfs_emu.cpio.gz"), "wb") as raw:
    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=6, mtime=0) as g:
        g.write(head + entry("emu-init", SHIM.encode(), 0o100755) + trailer)
open(os.path.join(OUT, "emu-init"), "w").write(SHIM)
log("initramfs_emu.cpio.gz written: vendor cpio bytes %d + 1 added entry (emu-init)" % len(head))

# ---------------------------------------------------------------- p1: FAT16
def fat16(path, total_bytes, start_lba, files, spc=16, label="boot"):
    """Minimal FAT16 image: one boot sector, 2 FATs, 512 root entries, 8.3 + VFAT long names."""
    rsvd, nfats, nroot = 1, 2, 512
    total_sect = total_bytes // SS
    fat_sect = 1
    while True:
        data_start = rsvd + nfats * fat_sect + nroot * 32 // SS
        clusters = (total_sect - data_start) // spc
        need = (clusters + 2 + SS // 2 - 1) // (SS // 2)
        if need == fat_sect:
            break
        fat_sect = need
    assert 4085 <= clusters <= 65524, clusters
    fat = bytearray(fat_sect * SS)
    fat[0:4] = b"\xf8\xff\xff\xff"                       # FAT[0]=media, FAT[1]=EOC
    root = bytearray(nroot * 32)
    lbl = label.upper().encode().ljust(11, b" ")
    root[0:32] = lbl + bytes([0x08]) + bytes(20)          # volume label entry

    def checksum(s11):
        c = 0
        for b in s11:
            c = (((c & 1) << 7) + (c >> 1) + b) & 0xFF
        return c
    ddate = ((2026 - 1980) << 9) | (11 << 5) | 9           # 2026-11-09 00:00:00
    dtime = 0
    used, clu_next, out, nent = set(), 2, {}, 1

    def write_clusters(data):
        nonlocal clu_next
        n = max(1, (len(data) + spc * SS - 1) // (spc * SS))
        first = clu_next
        for i in range(n):
            struct.pack_into("<H", fat, 2 * (clu_next + i), (clu_next + i + 1) if i < n - 1 else 0xFFFF)
            chunk = data[i * spc * SS:(i + 1) * spc * SS]
            out[data_start + (first - 2 + i) * spc] = chunk + b"\0" * (spc * SS - len(chunk))
        clu_next += n
        return first
    for name, data in files:
        if name.startswith(".") and name.count(".") == 1:
            base, ext = "", name[1:]
        elif "." in name:
            base, _, ext = name.rpartition(".")
        else:
            base, ext = name, ""
        fits = base and len(base) <= 8 and len(ext) <= 3 and name.isupper() and name.replace(".", "").replace("_", "").isalnum()
        if fits:                                         # all-uppercase 8.3 name: short entry only
            s11, ents = base.ljust(8).encode() + ext.ljust(3).encode(), []
        else:                                            # long name: LFN entries + generated ~N short name
            k = 1
            while True:
                cb = "".join(c if c.isalnum() else "_" for c in base.replace(".", "_"))[:6].upper()
                ce = "".join(c if c.isalnum() else "_" for c in ext)[:3].upper()
                s11 = ("%s~%d" % (cb, k)).ljust(8).encode() + ce.ljust(3).encode()
                if s11 not in used:
                    break
                k += 1
            used.add(s11)
            u = name.encode("utf-16-le") + b"\0\0"
            u += b"\xff" * ((-len(u)) % 26)
            parts = [u[i:i + 26] for i in range(0, len(u), 26)]
            ents = []
            for i, part in enumerate(reversed(parts)):
                seq = (len(parts) - i) | (0x40 if i == 0 else 0)
                ents.append(bytes([seq]) + part[:10] + bytes([0x0F, 0, checksum(s11)]) + part[10:22] + b"\0\0" + part[22:26])
        first = write_clusters(data)
        tail = bytes([0x20, 0, 0]) + struct.pack("<HHHHH", dtime, ddate, ddate, 0, dtime) + struct.pack("<HHI", ddate, first, len(data))
        for e in ents + [s11 + tail]:
            root[nent * 32:(nent + 1) * 32] = e
            nent += 1
    assert clu_next <= clusters + 2, "p1 too small"
    bpb = bytearray(SS)
    bpb[0:3] = b"\xeb\x3c\x90"
    bpb[3:11] = b"mkfs.fat"
    struct.pack_into("<HBHBHHB", bpb, 11, SS, spc, rsvd, nfats, nroot, 0, 0xF8)   # bps,spc,rsvd,fats,rootents,tot16,media
    struct.pack_into("<HHHI", bpb, 22, fat_sect, 32, 8, start_lba)
    struct.pack_into("<I", bpb, 32, total_sect)
    bpb[36:39] = bytes([0x80, 0, 0x29])
    struct.pack_into("<I", bpb, 39, 0x20261109)
    bpb[43:54] = lbl
    bpb[54:62] = b"FAT16   "
    bpb[510:512] = b"\x55\xaa"
    with open(path, "wb") as f:
        f.truncate(total_bytes)
        f.seek(0); f.write(bpb)
        for k in range(nfats):
            f.seek((rsvd + k * fat_sect) * SS); f.write(fat)
        f.seek((rsvd + nfats * fat_sect) * SS); f.write(root)
        for sec in sorted(out):
            f.seek(sec * SS); f.write(out[sec])
    return dict(clusters=clusters, fat_sectors=fat_sect, data_start_sector=data_start, files=len(files))
p1_files = [(n, boot_files[n]) for n in ("BOOT.BIN", "uImage", "system.dtb", "boot.scr", "base.bit.bin", "base.dtbo", "rootfs.cpio.gz.u-boot")]
p1_files += [("PRODUCT", b"N40\n"), ("OEM", b"kiloview\n"), ("VERSION", b"3.10.0012.0315\n"),
             (".label", b"boot\n"), ("SERIAL_NO", b"EMU-N40-000001\n")]
info = fat16(os.path.join(OUT, "p1.img"), P[0][1], START, p1_files)
log("p1.img FAT16", info)

# ---------------------------------------------------------------- p2: rootfs
rdir = os.path.join(OUT, "rootfs_dir")
if not os.path.isdir(os.path.join(rdir, "etc")):
    os.makedirs(rdir, exist_ok=True)
    log(run(["tar", "-xzf", ROOTFS_TGZ, "-C", rdir, "--no-same-owner", "--warning=no-unknown-keyword"]))
rt = tarfile.open(ROOTFS_TGZ, mode="r:gz")
members = rt.getmembers()
total = sum(m.size for m in members if m.isreg())
nonroot = [(m.name.lstrip("./"), m.uid, m.gid) for m in members if m.uid or m.gid]
log("rootfs: %d members, %d bytes of regular file data, %d members not owned by 0:0" % (len(members), total, len(nonroot)))
p2 = os.path.join(OUT, "p2.img")
if not os.path.exists(p2):
    open(p2, "wb").truncate(P[1][1])   # pre-sized file: cephfs refuses the fallocate mke2fs uses to grow the image
    run(["mkfs.ext4", "-F", "-q", "-b", "4096", "-L", "root", "-d", rdir,
         "-O", "has_journal,ext_attr,resize_inode,dir_index,filetype,extent,flex_bg,sparse_super,large_file,huge_file,dir_nlink,extra_isize", p2])
    st = run(["debugfs", "-R", "stats", p2])
    ic = int([l for l in st.splitlines() if "Inode count" in l][0].split(":")[1])
    fi = int([l for l in st.splitlines() if "Free inodes" in l][0].split(":")[1])
    cmds = ["sif <%d> uid 0" % i for i in range(12, ic - fi + 1)] + ["sif <%d> gid 0" % i for i in range(12, ic - fi + 1)]
    for name, uid, gid in nonroot:
        for fld, v in (("uid", uid), ("gid", gid)):
            cmds.append('sif "/%s" %s %d' % (name, fld, v))
    cf = os.path.join(OUT, "debugfs_cmds.txt")
    open(cf, "w").write("\n".join(cmds) + "\n")
    res = run(["debugfs", "-w", "-f", cf, p2])
    os.remove(cf)
    log("p2.img: %d inodes, %d free; ownership normalised to the archive's uid/gid (%d debugfs commands)" % (ic, fi, len(cmds)))
    log(res.strip().splitlines()[-3:])
for name, pn, _ in (("p3.img", P[2][1], 0), ("p4.img", P[3][1], 0)):
    if not os.path.exists(os.path.join(OUT, name)):
        open(os.path.join(OUT, name), "wb").truncate(pn)
        run(["mkfs.ext4", "-F", "-q", "-b", "4096", "-O", "has_journal,ext_attr,resize_inode,dir_index,filetype,extent,flex_bg,sparse_super,large_file,huge_file,dir_nlink,extra_isize", os.path.join(OUT, name)])
        log(name, "written")

# ---------------------------------------------------------------- MBR + disk
img = os.path.join(OUT, "disk_base.img")
starts, s = [], START
for _, size, _ in P:
    starts.append(s); s += size // SS
with open(img, "wb") as f:
    f.truncate(s * SS)
    mbr = bytearray(SS)
    for i, ((name, size, typ), st) in enumerate(zip(P, starts)):
        e = bytearray(16)
        e[0] = 0x80 if i == 0 else 0
        e[1:4] = b"\xfe\xff\xff"; e[4] = typ; e[5:8] = b"\xfe\xff\xff"
        struct.pack_into("<II", e, 8, st, size // SS)
        mbr[446 + 16 * i:446 + 16 * (i + 1)] = e
        # copy only the allocated extents (SEEK_DATA/SEEK_HOLE) so disk.img stays sparse
        sfd = os.open(os.path.join(OUT, name + ".img"), os.O_RDONLY)
        limit = size
        pos = 0
        while True:
            try:
                d = os.lseek(sfd, pos, os.SEEK_DATA)
            except OSError:
                break
            if d >= limit:
                break
            try:
                h = min(os.lseek(sfd, d, os.SEEK_HOLE), limit)
            except OSError:
                h = limit
            f.seek(st * SS + d)
            while d < h:
                b = os.pread(sfd, min(8 << 20, h - d), d)
                if not b:
                    break
                f.write(b)
                d += len(b)
            pos = h
        os.close(sfd)
    mbr[510:512] = b"\x55\xaa"
    f.seek(0); f.write(mbr)
log("disk_base.img: %d sectors (%.2f GiB nominal), %d bytes on disk" % (s, s * SS / GiB, os.stat(img).st_blocks * 512))
