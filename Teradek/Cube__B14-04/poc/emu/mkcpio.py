"""Pack a directory tree into a newc-format gzip-compressed cpio initramfs.
usage: python -I mkcpio.py <rootdir> <out.cpio.gz> [node=<relpath>:<major>:<minor> ...]
Extra `node=` arguments add character-device entries without touching the host filesystem.
"""
import gzip, os, stat, sys

def pad4(n):
    return (-n) % 4

def main():
    root, out = sys.argv[1], sys.argv[2]
    ino = 100
    def emit(gz, name, mode, nlink, body, rmajor=0, rminor=0):
        nonlocal ino
        ino += 1
        namesz = len(name.encode()) + 1
        try:
            st = os.lstat(root if name == "." else os.path.join(root, name))
        except FileNotFoundError:
            st = os.lstat(root)
        hdr = b"070701" + b"".join(b"%08X" % int(x) for x in (
            ino, mode, st.st_uid, st.st_gid, nlink, st.st_mtime, len(body),
            0, 0, rmajor, rminor, namesz, 0)) + name.encode() + b"\0"
        gz.write(hdr + b"\0" * pad4(len(hdr)))
        gz.write(body + b"\0" * pad4(len(body)))
    with gzip.GzipFile(out, "wb", compresslevel=6, mtime=0) as gz:
        emit(gz, ".", stat.S_IFDIR | 0o755, 2, b"")
        for d, dns, fns in os.walk(root):
            for n in sorted(dns + fns):
                path = os.path.join(d, n)
                name = os.path.relpath(path, root)
                st = os.lstat(path)
                if stat.S_ISLNK(st.st_mode):
                    emit(gz, name, st.st_mode, 1, os.readlink(path).encode())
                elif stat.S_ISDIR(st.st_mode):
                    emit(gz, name, st.st_mode, 2, b"")
                elif stat.S_ISREG(st.st_mode):
                    emit(gz, name, st.st_mode, 1, open(path, "rb").read())
                else:
                    raise SystemExit("unsupported file type: " + path)
        for extra in sys.argv[3:]:
            kind, spec = extra.split("=", 1)
            if kind != "node":
                raise SystemExit("unknown extra: " + extra)
            name, major, minor = spec.rsplit(":", 2)
            emit(gz, name, stat.S_IFCHR | 0o600, 1, b"", int(major), int(minor))
        trailer = (b"070701" + b"0" * 88 + b"0000000B" + b"0" * 8
                  + b"TRAILER!!!\0")
        gz.write(trailer + b"\0" * pad4(len(trailer)))
    print("wrote", out, os.path.getsize(out), "bytes,", ino - 100, "entries")

main()
