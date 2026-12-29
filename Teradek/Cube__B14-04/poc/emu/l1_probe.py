"""Build a tiny static ARM ELF (hand-assembled, no libc) that shows how the running kernel treats
legacy OABI `svc #0x900000+nr` syscalls (the convention used by the Teradek uClibc 0.9.29).
usage: python -I l1_probe.py <out_elf>
Every result is printed with EABI write(2) calls; return values are shown as 8 hex digits.
"""
import struct, sys
import capstone

BASE, HDR = 0x8000, 84          # fixed load address, 52-byte ELF header + one 32-byte program header
insns, lit, labels = [], [], {}

def L(hint, word, fix=None):
    insns.append({"word": word, "fix": fix, "hint": hint})
def label(name):
    labels[name] = len(insns)
def mov_imm(rd, imm):
    L("mov r%d, #%d" % (rd, imm), 0xE3A00000 | (rd << 12) | (imm & 0xFF))
def ldr_lit(rt, sym):
    L("ldr r%d, =%s" % (rt, sym), 0xE59F0000 | (rt << 12), ("lit", len(lit)))
    lit.append(sym)
def svc(imm):
    L("svc #0x%x" % imm, 0xEF000000 | imm)
def b_cond(cond, target):
    L("b%s %s" % ({0: "", 1: "ne"}[cond], target), 0x0A000000 | (cond << 28), ("b", target))
def bl(target):
    L("bl %s" % target, 0xEB000000, ("b", target))
def say(sym):                            # EABI write(1, sym, len(sym))
    ldr_lit(1, sym); ldr_lit(2, "l" + sym); mov_imm(0, 1); mov_imm(7, 4); svc(0)
def marker_write(imm, r7):               # write(1, "SYSCALL-RAN", 12) with the given convention
    ldr_lit(1, "mark"); ldr_lit(2, "lmark"); mov_imm(0, 1); mov_imm(7, r7); svc(imm)
def result(tag="rx"):                           # keep r0, print "], r0=0x", then the saved value in hex
    L("mov r10, r0", 0xE1A0A000); say(tag); bl("hexprint")
def mmap2(imm, r7):                     # mmap2(0, 0x1000, RW, PRIVATE|ANONYMOUS, -1, 0)
    L("mvn r5, #0", 0xE3E05000); L("str r5, [sp]", 0xE58D5000); mov_imm(5, 0); L("str r5, [sp, #4]", 0xE58D5004)
    mov_imm(0, 0); mov_imm(1, 0x10); mov_imm(2, 3); mov_imm(3, 0x22); mov_imm(7, r7); svc(imm)

ldr_lit(9, "digits")
say("a"); marker_write(0x900004, 0);  result()     # A
say("b"); marker_write(0x900004, 4);  result()     # B
say("c"); marker_write(0, 4);         result()     # C
say("d"); mmap2(0x9000C0, 0);         result("rx2")                   # D
say("e"); mov_imm(0, 42); mov_imm(7, 0); svc(0x900001); result("rx2")                   # E
say("f"); mov_imm(0, 7);  mov_imm(7, 1); svc(0)                     # F
L("b .", 0xEAFFFFFE)

label("hexprint")                            # r0 -> 8 hex digits + "\n" on fd 1 (EABI write)
L("mov r4, r10", 0xE1A0400A); ldr_lit(1, "buf"); mov_imm(2, 8); mov_imm(3, 28)
label("loop")
L("mov r5, r4, lsr r3", 0xE1A05334); L("and r5, r5, #15", 0xE205500F); L("ldrb r6, [r9, r5]", 0xE7D96005)
L("strb r6, [r1], #1", 0xE4C16001); L("sub r3, r3, #4", 0xE2433004); L("subs r2, r2, #1", 0xE2522001); b_cond(1, "loop")
mov_imm(5, 10); L("strb r5, [r1]", 0xE5C15000)
ldr_lit(1, "buf"); mov_imm(2, 9); mov_imm(0, 1); mov_imm(7, 4); svc(0)
L("bx lr", 0xE12FFF1E)

strings = {
    "digits": b"0123456789abcdef", "buf": b"\0" * 12, "mark": b"SYSCALL-RAN",
    "a": b"A) svc #0x900004, r7=0   (Teradek libc style)      -> [",
    "b": b"B) svc #0x900004, r7=4                             -> [",
    "c": b"C) svc #0,        r7=4   (EABI)                    -> [",
    "d": b"D) svc #0x9000c0 (mmap2), r7=0 (Teradek libc style)",
    "e": b"E) svc #0x900001 (exit 42), r7=0: not honoured",
    "f": b"F) svc #0 with r7=1 (EABI exit(7)) - init terminates\n",
    "rx": b"], r0=0x", "rx2": b" -> r0=0x",
}
pool = len(insns) * 4
data = pool + 4 * len(lit)
sym = {}
for name in strings:
    if data % 4: data += 4 - data % 4
    sym[name] = BASE + HDR + data
    data += len(strings[name])
for name in strings:
    if name != "digits": sym["l" + name] = len(strings[name])

words = []
for i, ins in enumerate(insns):
    w = ins["word"]
    if ins["fix"] and ins["fix"][0] == "lit":
        w |= ((pool + 4 * ins["fix"][1]) - (4 * i + 8)) & 0xFFF
    elif ins["fix"]:
        off = 4 * labels[ins["fix"][1]] - (4 * i + 8)
        assert off % 4 == 0 and -0x8000000 <= off // 4 < 0x8000000
        w |= (off // 4) & 0xFFFFFF
    words.append(w)
body = b"".join(struct.pack("<I", w) for w in words)
for name in lit:
    body += struct.pack("<I", sym[name])
for name in strings:
    while len(body) % 4: body += b"\0"
    assert sym[name] == BASE + HDR + len(body), name
    body += strings[name]

entry = BASE + HDR
ident = b"\x7fELF" + bytes([1, 1, 1, 0, 0]) + b"\0" * 7
ehdr = struct.pack("<16sHHIIIIIHHHHHH", ident, 2, 40, 1, entry, 52, 0, 0x05000200, 52, 32, 1, 40, 0, 0)
phdr = struct.pack("<8I", 1, 0, BASE, BASE, HDR + len(body), HDR + len(body), 7, 0x1000)   # RWX: scratch buffer shares the segment
open(sys.argv[1], "wb").write(ehdr + phdr + body)
if len(sys.argv) > 2:
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    for ins in md.disasm(b"".join(struct.pack("<I", w) for w in words), entry):
        print("%08x  %-8s %s" % (ins.address, ins.mnemonic, ins.op_str))
