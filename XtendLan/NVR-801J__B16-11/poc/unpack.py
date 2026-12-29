#!/usr/bin/env python3
"""B16-11 unpacker (read-only on the firmware): outer zip -> inner zip -> uImage-capped CramFS
partitions -> 7z extraction (modes/links restored from 7z metadata) -> Sofia.tar.lzma -> Sofia.
usage: unpack.py <firmware.zip> <work_dir>
"""
import io, json, lzma, os, stat, struct, sys, tarfile, zipfile, zlib, hashlib, subprocess
from pathlib import Path

fw = Path(sys.argv[1])
work = Path(sys.argv[2])
dl = work / "dl"; partdir = work / "parts"; fsdir = work / "fs"; exdir = work / "ex"
for d in (dl, partdir, fsdir, exdir):
    d.mkdir(parents=True, exist_ok=True)

print("outer sha256", hashlib.sha256(fw.read_bytes()).hexdigest())
outer = zipfile.ZipFile(fw)
print("outer:", outer.namelist())
inner_name = [n for n in outer.namelist() if n.lower().endswith(".bin")][0]
inner_bytes = outer.read(inner_name)
print("inner", inner_name, len(inner_bytes), "bytes sha256", hashlib.sha256(inner_bytes).hexdigest())
inner = zipfile.ZipFile(io.BytesIO(inner_bytes))
for zi in inner.infolist():
    print("  inner entry %-24s size=%d" % (zi.filename, zi.file_size))
inner.extractall(dl)

parts = ("romfs", "user", "web", "custom", "logo")
for p in parts:
    d = (dl / ("%s-x.cramfs.img" % p)).read_bytes()
    magic, hcrc, utime, size, load, ep, dcrc, uos, uarch, utyp, ucomp = struct.unpack(">7I4B", d[:32])
    csize = struct.unpack("<I", d[64 + 4:64 + 8])[0]
    hname = d[32:64].split(b"\0")[0].decode("latin1")
    print("    name=%r header_crc_ok=%s" % (hname, zlib.crc32(d[:4] + b"\0" * 4 + d[8:64]) == hcrc))
    ok = zlib.crc32(d[64:64 + size]) == dcrc
    print("  %-6s uImage magic=%08x load=0x%08x ep=0x%08x size=%d datacrc_ok=%s cramfs@0x40 magic=%08x size=%d"
          % (p, magic, load, ep, size, ok, struct.unpack("<I", d[64:68])[0], csize))
    (partdir / ("%s.img" % p)).write_bytes(d)
    (fsdir / ("%s.cramfs" % p)).write_bytes(d[64:])

# 7z extract with metadata
nodes = {}
for p in parts:
    out = exdir / p
    out.mkdir(exist_ok=True)
    subprocess.run(["7z", "x", "-y", "-o" + str(out), str(fsdir / (p + ".cramfs"))],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    report = subprocess.check_output(["7z", "l", "-slt", str(fsdir / (p + ".cramfs"))]).decode("utf-8", "surrogateescape")
    for entry in report.split("\n\n"):
        row = dict(s.split(" = ", 1) for s in entry.splitlines() if " = " in s)
        if "Mode" not in row or "Path" not in row:
            continue
        name = row["Path"]
        if name.startswith("/") or ".." in Path(name).parts:
            raise SystemExit("bad path " + name)
        f = out / name
        if not f.exists() and not f.is_symlink():
            continue
        m = row["Mode"]
        if m[0] == "l":
            target = os.fsdecode(f.read_bytes())
            f.unlink()
            f.symlink_to(target)
        elif m[0] == "c":
            nodes[name] = int(row.get("Size", "0"))
            f.unlink()
        elif m[0] in "-d":
            if not f.is_symlink():
                f.chmod(int("".join("0" if x == "-" else "1" for x in m[1:]), 2))
    print("  extracted", p, "->", out)
(work / "char_nodes.json").write_text(json.dumps(nodes))
print("char nodes:", nodes)

buf = (exdir / "user/bin/Sofia.tar.lzma").read_bytes()
tf = tarfile.open(fileobj=io.BytesIO(lzma.decompress(buf)))
print("Sofia.tar.lzma:", [(m.name, m.size) for m in tf.getmembers()])
m0 = tf.getmembers()[0]
sofia = work / "Sofia"
sofia.write_bytes(tf.extractfile(m0).read())
sofia.chmod(0o755)
print("Sofia sha256", hashlib.sha256(sofia.read_bytes()).hexdigest(), "size", sofia.stat().st_size)
