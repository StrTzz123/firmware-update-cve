#!/usr/bin/env python3
"""B01-09 (AVM FRITZ!Box 7530 / FRITZ!OS 08.26) - static re-verification helper.

Usage: python -I verify_static.py <firmware.image> <rootfs_dir> <out_dir>

Read-only. Unpacks nothing: <rootfs_dir> must already hold the unsquashfs tree of
var/tmp/filesystem.image.  Writes evidence text files into <out_dir>.
"""
import hashlib
import os
import struct
import sys
import tarfile

fw, rootfs, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
P = os.path.join


def w(name, text):
    with open(P(out, name), "w") as f:
        f.write(text)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- image tar
lines = ["sha256 %s  %s" % (sha256(fw), fw), ""]
members = {}
with tarfile.open(fw, "r:") as t:
    for m in t.getmembers():
        lines.append("%8d  %s" % (m.size, m.name))
        if m.isfile():
            members[m.name] = t.extractfile(m).read()
lines.append("")
sig = members["./var/signature"]
lines.append("var/signature size = %d bytes, sha256 = %s" % (len(sig), hashlib.sha256(sig).hexdigest()))
w("01_image_tar.txt", "\n".join(lines) + "\n")

# ------------------------------------------------------------- public keys
lines = []
keys = {}
for i in range(1, 10):
    p = P(rootfs, "etc", "avm_firmware_public_key%d" % i)
    if os.path.lexists(p):
        keys[i] = open(p).read().split()
        lines.append("etc/avm_firmware_public_key%d: exists, mode=%o, uid=%d, %d fields, field[0]=%s..., e=%s, modulus bits=%d"
                     % (i, os.stat(p).st_mode & 0o7777, os.stat(p).st_uid, len(keys[i]), keys[i][0][:16], keys[i][1],
                        int(keys[i][0], 16).bit_length()))
    else:
        lines.append("etc/avm_firmware_public_key%d: absent" % i)
        break
p = P(rootfs, "etc", "plugin_global_key.pem")
lines.append("etc/plugin_global_key.pem: %s" % ("EXISTS" if os.path.lexists(p) else "absent"))
w("02_public_keys.txt", "\n".join(lines) + "\n")


# ------------------------------------------------------------------- RSA
def pkcs1_check(sig, n, e):
    m = pow(int.from_bytes(sig, "big"), e, n)
    em = m.to_bytes((n.bit_length() + 7) // 8, "big")
    return em


lines = []
for i, (mod, exp) in keys.items():
    n, e = int(mod, 16), int(exp, 16)
    em = pkcs1_check(sig, n, e)
    ok = em[:2] == b"\x00\x01" and b"\x00" in em[2:]
    lines.append("key%d: sig^e mod n = %s" % (i, em.hex()))
    lines.append("key%d: PKCS#1 v1.5 type-1 padding valid: %s" % (i, ok))
w("03_rsa_raw.txt", "\n".join(lines) + "\n")

# ------------------------------------------------------- ELF vaddr -> file
class Elf:
    def __init__(self, path):
        self.b = open(path, "rb").read()
        assert self.b[:4] == b"\x7fELF" and self.b[4] == 1 and self.b[5] == 1, "expect ELF32 LE"
        self.phoff, self.shoff = struct.unpack_from("<II", self.b, 0x1C)
        self.phentsize, self.phnum = struct.unpack_from("<HH", self.b, 0x2A)
        self.sections = []
        if self.shoff:
            shentsize, shnum, shstrndx = struct.unpack_from("<HHH", self.b, 0x2E)
            shs = [struct.unpack_from("<10I", self.b, self.shoff + k * shentsize) for k in range(shnum)]
            stro = shs[shstrndx][4]
            for s in shs:
                name = self.b[stro + s[0]: self.b.index(b"\0", stro + s[0])].decode()
                self.sections.append((name, s[3], s[4], s[1], s[5]))  # name, addr, off, type, size
        self.symbols = {}
        self.plt = {}
        self._dynsym()

    def off(self, va):
        for k in range(self.phnum):
            p_type, p_off, p_va, _pa, p_filesz = struct.unpack_from("<5I", self.b, self.phoff + k * self.phentsize)
            if p_type == 1 and p_va <= va < p_va + p_filesz:
                return va - p_va + p_off
        raise ValueError("vaddr 0x%x not mapped" % va)

    def cstr(self, va):
        o = self.off(va)
        return self.b[o:self.b.index(b"\0", o)].decode("latin1")

    def _dynsym(self):
        for name, addr, off, typ, size in self.sections:
            if name == ".dynsym":
                strtab = [s for s in self.sections if s[0] == ".dynstr"][0]
                for k in range(size // 16):
                    st_name, st_value, _sz, st_info, _o, st_shndx = struct.unpack_from("<IIIBBH", self.b, off + k * 16)
                    nm = self.b[strtab[2] + st_name: self.b.index(b"\0", strtab[2] + st_name)].decode("latin1")
                    bind = st_info >> 4
                    if st_shndx != 0 and nm and bind in (1, 2):  # GLOBAL/WEAK, defined
                        self.symbols[nm] = st_value
            if typ in (6, 7):  # SHT_DYNAMIC / SHT_NOTE: find DT_JMPREL via .dynamic
                pass
        # PLT: parse .rel.plt (Elf32_Rel entries: r_offset, r_info) -> .plt stubs of 12 bytes after 20-byte header
        for name, addr, off, typ, size in self.sections:
            if name == ".rel.plt":
                dynsym = [s for s in self.sections if s[0] == ".dynsym"][0]
                dynstr = [s for s in self.sections if s[0] == ".dynstr"][0]
                plt = [s for s in self.sections if s[0] == ".plt"][0]
                for k in range(size // 8):
                    r_off, r_info = struct.unpack_from("<II", self.b, off + k * 8)
                    sym_i = r_info >> 8
                    st_name = struct.unpack_from("<I", self.b, dynsym[2] + sym_i * 16)[0]
                    nm = self.b[dynstr[2] + st_name: self.b.index(b"\0", dynstr[2] + st_name)].decode("latin1")
                    self.plt[plt[1] + 20 + 12 * k] = nm


def disasm(elf, start, length):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    res = []
    for ins in md.disasm(elf.b[elf.off(start): elf.off(start) + length], start):
        ann = ""
        if ins.mnemonic.startswith("bl") or ins.mnemonic.startswith("b"):
            try:
                tgt = int(ins.op_str.lstrip("#"), 16)
            except ValueError:
                tgt = None
            if tgt is not None:
                nm = elf.plt.get(tgt)
                if nm:
                    ann = "   ; <%s@plt>" % nm
        res.append("%8x:  %-8s %s%s" % (ins.address, ins.mnemonic, ins.op_str, ann))
    return res


bins = {
    "usr/bin/fwupdate": P(rootfs, "usr/bin/fwupdate"),
    "usr/bin/fwstream": P(rootfs, "usr/bin/fwstream"),
    "lib/libfwupdate.so": P(rootfs, "lib/libfwupdate.so"),
    "lib/libavmcrypto.so": P(rootfs, "lib/libavmcrypto.so"),
}
lines = []
E = {}
for rel, p in bins.items():
    rp = os.path.realpath(p)
    e = Elf(rp)
    E[rel] = e
    lines.append("%s -> %s" % (rel, os.path.relpath(rp, rootfs)))
    lines.append("   size=%d sha256=%s" % (len(e.b), hashlib.sha256(e.b).hexdigest()))
    lines.append("   type=%s machine=%d entry=0x%x" % ({2: "EXEC", 3: "DYN"}.get(struct.unpack_from("<H", e.b, 16)[0], "?"),
                                                     struct.unpack_from("<H", e.b, 18)[0], struct.unpack_from("<I", e.b, 24)[0]))
    wanted = ["signature_check", "signature_set_crc", "signature_get_crc", "call_install_file", "signature_stream_write",
              "signature_stream_init", "signature_stream_exit", "get_fwstream_error_and_crc", "ac_check_signature",
              "ac_build_public_rsa_key_from_hexstrings", "main"]
    for nme in wanted:
        if nme in e.symbols:
            lines.append("   defines %s @ 0x%x" % (nme, e.symbols[nme]))
        if nme in e.plt:
            lines.append("   PLT stub %s @ 0x%x" % (nme, e.plt[nme]))
    lines.append("")
w("04_elf_symbols.txt", "\n".join(lines) + "\n")

# ------------------------------------------- fwupdate: signature call sites
fwu = E["usr/bin/fwupdate"]
lines = ["usr/bin/fwupdate (sha256 %s)" % hashlib.sha256(fwu.b).hexdigest(),
         "PLT stubs: %s" % {k: hex(v) for k, v in fwu.plt.items() if k in ("signature_check", "call_install_file", "signature_set_crc", "get_fwstream_error_and_crc", "move_dir")}]
import capstone
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
# scan whole executable segment(s) for bl/b to the relevant PLT stubs
text_sec = [s for s in fwu.sections if s[0] == ".text"][0]
calls = {}
for ins in md.disasm(fwu.b[text_sec[2]: text_sec[2] + text_sec[4]], text_sec[1]):
    if ins.mnemonic in ("bl", "b", "blx"):
        try:
            tgt = int(ins.op_str.lstrip("#"), 16)
        except ValueError:
            continue
        nm = fwu.plt.get(tgt)
        if nm:
            calls.setdefault(nm, []).append(ins.address)
for nm in ("get_fwstream_error_and_crc", "signature_set_crc", "signature_check", "call_install_file", "move_dir_ex", "move_dir"):
    for k, v in calls.items():
        if k == nm or (nm == "move_dir" and k.startswith("move_dir")):
            lines.append("call sites of %s@plt in .text (0x%x-0x%x): %s" % (k, text_sec[1], text_sec[1] + text_sec[4], [hex(a) for a in v]))
w("05_fwupdate_callsites.txt", "\n".join(lines) + "\n")

# excerpts around both signature_check call sites and the call_install_file call site
def excerpt(elf, name, ranges):
    res = []
    for title, start, end in ranges:
        res.append("---- %s 0x%x-0x%x" % (title, start, end))
        res += disasm(elf, start, end - start)
        res.append("")
    w(name, "\n".join(res) + "\n")


sites = calls.get("signature_check", [])
ranges = [("signature_check call site", s - 0x2c, s + 0x14) for s in sites]
ci = calls.get("call_install_file", [])
ranges += [("call_install_file call site", s - 0x3c, s + 0x10) for s in ci]
excerpt(fwu, "06_fwupdate_excerpt.txt", ranges)

# ------------------------------------------ libfwupdate.so signature_check
lf = E["lib/libfwupdate.so"]
sc = lf.symbols.get("signature_check")
res = []
if sc is not None:
    # find function end: next defined symbol address
    ends = sorted(v for v in lf.symbols.values() if v > sc)
    end = ends[0] if ends else sc + 0x400
    res.append("lib/libfwupdate.so signature_check @0x%x (next symbol 0x%x)" % (sc, end))
    for ins in md.disasm(lf.b[lf.off(sc): lf.off(sc) + (end - sc)], sc):
        ann = ""
        if ins.mnemonic.startswith("bl") or ins.mnemonic.startswith("b"):
            try:
                tgt = int(ins.op_str.lstrip("#"), 16)
                nm = lf.plt.get(tgt)
                if nm:
                    ann = "   ; <%s@plt>" % nm
            except ValueError:
                pass
        # literal pool loads / string refs: try ldr rX,[pc,#imm] then value -> cstring
        if ins.mnemonic == "ldr" and "[pc" in ins.op_str:
            try:
                imm = int(ins.op_str.split("#")[1].rstrip("]"), 16)
                pc = (ins.address + 8) & ~3
                val = struct.unpack_from("<I", lf.b, lf.off(pc + imm))[0]
                cand = "   ; =0x%x" % val
                try:
                    s = lf.cstr(val)
                    if s.isprintable() and len(s) > 2:
                        cand += ' "%s"' % s
                except Exception:
                    pass
                ann += cand
            except Exception:
                pass
        if ins.mnemonic == "add" and "pc" in ins.op_str:
            pass
        res.append("%8x:  %-8s %s%s" % (ins.address, ins.mnemonic, ins.op_str, ann))
w("07_signature_check_disasm.txt", "\n".join(res) + "\n")

# strings of interest with their vaddr
lines = []
needles = {
    "lib/libfwupdate.so": [b"signature missing or wrong", b"avm_firmware_public_key", b"plugin_global_key.pem",
                           b"install requests downgrade", b"signature_check.cpp", b"-f", b"-d", b"var/install",
                           b"install_out.log", b"install_error.log"],
    "usr/bin/fwupdate": [b"get_fwstream_error_and_crc() returned", b"missing install script", b"fwstream",
                         b"sigcrc", b"var/unpack/signature", b"/var/update", b"file:///", b"http://", b"https://",
                         b"webui_url", b"tr069fw", b"firmware_update.image", b"tar xvf"],
    "usr/bin/fwstream": [b"total=%u ret=%d sub_ret=%d sigcrc=%s", b"killall", b"not allowed tar content", b"Usage"],
    "lib/libavmcrypto.so": [b"MD5", b"RSA_PKCS1_PADDING", b" DigestInfo", b"MD5"],
}
for rel, p in bins.items():
    e = E[rel]
    b = e.b
    for nd in needles[rel]:
        idx = b.find(nd)
        found = []
        while idx != -1 and len(found) < 6:
            # map file offset -> vaddr
            va = None
            for name, addr, off, typ, size in e.sections:
                if typ != 8 and off <= idx < off + size and addr:
                    va = addr + idx - off
                    break
            # full string
            s0 = b.rfind(b"\0", 0, idx) + 1
            s1 = b.index(b"\0", idx)
            found.append("file 0x%x vaddr %s: %r" % (idx, ("0x%x" % va) if va else "?", b[s0:s1][:120].decode("latin1")))
            idx = b.find(nd, idx + 1)
        lines.append("%s :: %r" % (rel, nd.decode()))
        lines += ["    " + f for f in found] or ["    NOT FOUND"]
w("08_strings.txt", "\n".join(lines) + "\n")

# ------------------------------------------------------------- install script
inst = members["./var/install"].decode("latin1").split("\n")
w("09_install_script_numbered.txt", "".join("%4d  %s\n" % (i + 1, l) for i, l in enumerate(inst)))
w("10_content_version.txt", members["./var/content"].decode("latin1") + "\n" + members["./var/version"].decode("latin1") + "\n")
print("ok:", out)
