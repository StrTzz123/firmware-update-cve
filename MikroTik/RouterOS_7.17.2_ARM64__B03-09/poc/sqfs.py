#!/usr/bin/env python3
"""Minimal read-only SquashFS 4.0 reader (Python stdlib only: struct + lzma/zlib).
usage: sqfs.py <image.squashfs> <out_dir> [path ...]     (no paths = listing only)
"""
import struct, lzma, zlib, sys, os, hashlib

class Sqfs:
    def __init__(self, path):
        self.d = open(path, "rb").read()
        f = struct.unpack_from("<IIIIIHHHHHHQQQQQQQQ", self.d, 0)
        (self.magic, self.inodes, self.mkfs_time, self.block_size, self.fragments,
         self.compression, self.block_log, self.flags, self.no_ids, self.s_major,
         self.s_minor, self.root_inode, self.bytes_used, self.id_table_start,
         self.xattr_id_table_start, self.inode_table_start, self.directory_table_start,
         self.fragment_table_start, self.lookup_table_start) = f
        self._cache = {}
        self.frag_index = None

    def info(self):
        names = {1: "gzip", 2: "lzma", 3: "lzo", 4: "xz", 5: "lz4", 6: "zstd"}
        return ("magic=%08x version=%d.%d inodes=%d block_size=%d fragments=%d compression=%s "
                "flags=0x%04x root_inode=0x%X bytes_used=%d image_len=%d"
                % (self.magic, self.s_major, self.s_minor, self.inodes, self.block_size,
                   self.fragments, names.get(self.compression, self.compression), self.flags,
                   self.root_inode, self.bytes_used, len(self.d)))

    def decomp(self, raw):
        if self.compression == 4:
            return lzma.decompress(raw)
        if self.compression == 1:
            try:
                return zlib.decompress(raw)
            except zlib.error:
                return zlib.decompress(raw, 31)
        raise SystemExit("unsupported compression %d" % self.compression)

    def meta_block(self, start):
        c = self._cache.get(start)
        if c is not None:
            return c
        hdr = struct.unpack_from("<H", self.d, start)[0]
        size = hdr & 0x7FFF
        raw = self.d[start + 2: start + 2 + size]
        blk = raw if hdr & 0x8000 else self.decomp(raw)
        if len(self._cache) > 64:
            self._cache.clear()
        self._cache[start] = blk
        return blk

    def meta_read(self, start, offset, n):
        out = b""
        while n > 0:
            blk = self.meta_block(start)
            if offset >= len(blk):
                # the inode / listing continues in the next metadata block
                hdr = struct.unpack_from("<H", self.d, start)[0]
                start += 2 + (hdr & 0x7FFF)
                offset = 0
                continue
            chunk = blk[offset:offset + n]
            if not chunk:
                raise SystemExit("metadata read past block at 0x%X+0x%X" % (start, offset))
            out += chunk
            n -= len(chunk)
            if n > 0:
                hdr = struct.unpack_from("<H", self.d, start)[0]
                start += 2 + (hdr & 0x7FFF)
                offset = 0
        return out

    def read_inode(self, ref):
        start, off = self.inode_table_start + (ref >> 16), ref & 0xFFFF
        base = self.meta_read(start, off, 16)
        itype, mode, uid, gid, mtime, ino = struct.unpack("<HHHHII", base)
        n = {"type": itype, "mode": mode, "uid": uid, "gid": gid, "mtime": mtime, "ino": ino}
        bs = self.block_size
        if itype == 1:
            sb, nlink, fsize, offset, parent = struct.unpack("<IIHHI", self.meta_read(start, off + 16, 16))
            n.update(start_block=sb, offset=offset, size=fsize, parent=parent)
        elif itype == 8:
            nlink, fsize, sb, offset, parent, xattr = struct.unpack("<IIIIII", self.meta_read(start, off + 16, 24))
            n.update(start_block=sb, offset=offset, size=fsize, parent=parent)
        elif itype == 2:
            sb, frag, offset, fsize = struct.unpack("<IIII", self.meta_read(start, off + 16, 16))
            nb = fsize // bs if frag != 0xFFFFFFFF else (fsize + bs - 1) // bs
            sizes = struct.unpack("<%dI" % nb, self.meta_read(start, off + 32, 4 * nb))
            n.update(start_block=sb, frag=frag, offset=offset, size=fsize, sizes=sizes)
        elif itype == 9:
            sb, fsize, sparse, nlink, xattr = struct.unpack("<QQIII", self.meta_read(start, off + 16, 24))
            nb = (fsize + bs - 1) // bs
            sizes = struct.unpack("<%dI" % nb, self.meta_read(start, off + 40, 4 * nb))
            n.update(start_block=sb, frag=0xFFFFFFFF, offset=0, size=fsize, sizes=sizes)
        elif itype in (3, 10):
            nlink, tsize = struct.unpack("<II", self.meta_read(start, off + 16, 8))
            n.update(target=self.meta_read(start, off + 24, tsize))
        elif itype in (4, 11, 5, 12, 6, 13, 7, 14):
            nlink, rdev = struct.unpack("<II", self.meta_read(start, off + 16, 8))
            n.update(rdev=rdev)
        else:
            raise SystemExit("unknown inode type %d" % itype)
        return n

    def fragment(self, idx):
        if self.frag_index is None:
            cnt = (self.fragments + 511) // 512
            self.frag_index = struct.unpack("<%dQ" % cnt, self.d[self.fragment_table_start:
                                                               self.fragment_table_start + 8 * cnt])
        blk = self.meta_block(self.frag_index[idx // 512])   # index entries are absolute
        sb, size, _ = struct.unpack_from("<QII", blk, (idx % 512) * 16)
        return sb, size

    def read_file(self, n):
        out = bytearray()
        left = n["size"]
        pos = n["start_block"]
        for s in n["sizes"]:
            if left == 0:
                break
            sz = s & 0xFFFFFF
            if sz == 0:
                blk = b"\0" * self.block_size
            else:
                raw = self.d[pos:pos + sz]
                blk = raw if s & 0x1000000 else self.decomp(raw)
            pos += sz
            take = min(left, len(blk))
            out += blk[:take]
            left -= take
        if n["frag"] != 0xFFFFFFFF and left:
            sb, size = self.fragment(n["frag"])
            raw = self.d[sb:sb + (size & 0xFFFFFF)]
            blk = raw if size & 0x1000000 else self.decomp(raw)
            out += blk[n["offset"]:n["offset"] + left]
            left = 0
        if left:
            raise SystemExit("short read for inode %d" % n["ino"])
        return bytes(out)

    def listdir(self, n):
        buf = self.meta_read(self.directory_table_start + n["start_block"], n["offset"], n["size"] + 3)
        pos = 0
        while pos + 12 <= len(buf):
            count, start, ino = struct.unpack_from("<III", buf, pos)
            pos += 12
            for _ in range(count + 1):
                off, ioff, typ, nlen = struct.unpack_from("<HhHH", buf, pos)
                pos += 8
                name = buf[pos:pos + nlen + 1].decode("utf-8", "replace")
                pos += nlen + 1
                yield name, (start << 16) + off, ino + ioff

    def walk(self, ref=None, prefix=""):
        if ref is None:
            ref = self.root_inode
        n = self.read_inode(ref)
        if n["type"] in (1, 8):
            for name, child, ino in self.listdir(n):
                yield prefix + "/" + name, child
                yield from self.walk(child, prefix + "/" + name)

TYPES = {1: "dir", 2: "file", 3: "link", 4: "bdev", 5: "cdev", 6: "fifo", 7: "sock",
         8: "ldir", 9: "lfile", 10: "llink", 11: "lbdev", 12: "lcdev", 13: "lfifo", 14: "lsock"}

def main():
    img, out = sys.argv[1], sys.argv[2]
    want = set(sys.argv[3:])
    sq = Sqfs(img)
    print(sq.info())
    nfiles = 0
    total = 0
    for path, ref in sq.walk():
        n = sq.read_inode(ref)
        t = TYPES[n["type"]]
        extra = ""
        if t in ("file", "lfile"):
            nfiles += 1
            total += n["size"]
            extra = "size=%d" % n["size"]
        elif t in ("link", "llink"):
            extra = "-> %s" % n["target"].decode("utf-8", "replace")
        print("%s %04o %s %s" % (t, n["mode"] & 0o7777, path, extra))
        if path in want and t in ("file", "lfile"):
            data = sq.read_file(n)
            dst = os.path.join(out, path.lstrip("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(data)
            print("   EXTRACTED %s  %d bytes  sha256 %s" % (dst, len(data), hashlib.sha256(data).hexdigest()))
    print("regular files: %d, total bytes: %d" % (nfiles, total))

if __name__ == "__main__":
    main()
