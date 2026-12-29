#!/usr/bin/env python3
"""List the vendor code that QEMU executed in an emulation run.

usage: trace_symbols.py VXWORKS_ELF IN_ASM_LOG

"qemu-arm -d in_asm" logs every guest instruction block once, when QEMU first translates
it, i.e. when it is first executed. Each block gives a start address and the raw instruction
bytes. Blocks inside the vendor image are cut into ARM instruction words, every word is
compared with the word at the same address in the vendor file, and the instructions are
attributed to the symbols of the vendor image (functions with a size first; code outside
every sized function is attributed to the nearest preceding symbol).
"""
import bisect
import re
import struct
import sys

SHT_SYMTAB = 2
# Address of the "mov pc, r12" that performs the call (see llvm-objdump -d of TaskUpdata).
SITES = [
    (0x201932F8, "socket()"), (0x20193348, "bind()"), (0x2019335C, "listen()"),
    (0x20193380, "symFindByName(LOG_AddOneLog)"), (0x201933C4, "accept()"),
    (0x20193518, "recv() command header"), (0x20193550, "sscanf() format 1: EMR(V3.00)"),
    (0x20193580, "sscanf() format 2: EMR_loader(V3.00)"), (0x201935B0, "sscanf() format 3: FP_ARM"),
    (0x20193610, 'send() "File size error!"'), (0x20193734, "close() after a rejected header"),
    (0x20193774, 'send() "Start receive data!"'), (0x201937CC, "recv() image bytes"),
    (0x20193820, 'send() "Receive Error!"'), (0x20193878, 'send() "Receive complete!"'),
    (0x201938BC, 'send() "Start updata!"'), (0x201938DC, "semTake() front-panel path"),
    (0x2019390C, "msgQSend() front-panel path"), (0x20193A6C, 'send() "Start Erase flash!"'),
    (0x20193A94, "s29glSectorErase() main OS sectors"), (0x20193B64, "s29glSectorErase() loader sector"),
    (0x20193C58, 'send() "Start Write flash!"'), (0x20193C84, "s29glWrite()"),
    (0x20193D9C, 'send() "Updata done! Now Rebooting..."'), (0x20193DB8, "Reboot()"),
]


def cstr(data, off):
    return data[off:data.index(b"\0", off)].decode("latin1")


def main():
    elf_path, log_path = sys.argv[1:3]
    data = open(elf_path, "rb").read()
    shoff = struct.unpack_from("<I", data, 0x20)[0]
    shentsize, shnum = struct.unpack_from("<H", data, 0x2E)[0], struct.unpack_from("<H", data, 0x30)[0]
    secs = [struct.unpack_from("<10I", data, shoff + i * shentsize) for i in range(shnum)]

    def secname(i):
        return cstr(data, secs[struct.unpack_from("<H", data, 0x32)[0]][4] + secs[i][0])

    text = next(s for i, s in enumerate(secs) if secname(i) == ".text")
    t_addr, t_off, t_size = text[3], text[4], text[5]
    symtab = next(s for s in secs if s[1] == SHT_SYMTAB)
    strtab = secs[symtab[6]][4]
    sized, anysym = [], []
    for k in range(0, symtab[5], 16):
        nm, value, size, info, other, shndx = struct.unpack_from("<IIIBBH", data, symtab[4] + k)
        name = cstr(data, strtab + nm)
        if info & 0xF != 2 or not value or name.startswith("$"):   # STT_FUNC, not a mapping symbol
            continue
        if size:
            sized.append((value, size, name))
        anysym.append((value, size, name))
    sized.sort()
    anysym.sort()
    s_starts = [f[0] for f in sized]
    a_starts = [f[0] for f in anysym]

    def owner(addr):
        i = bisect.bisect_right(s_starts, addr) - 1
        if i >= 0 and addr < sized[i][0] + sized[i][1]:
            return sized[i][2]
        i = bisect.bisect_right(a_starts, addr) - 1
        return anysym[i][2] + " [unsized symbol]" if i >= 0 else "(no symbol)"

    blocks, words, addr, pos = 0, {}, None, 0
    for line in open(log_path, encoding="latin1"):
        m = re.match(r"^0x([0-9a-f]+):\s*(.*)$", line)
        if m:
            addr, pos = int(m.group(1), 16), 0
            rest = m.group(2).strip()
            if re.fullmatch(r"[0-9a-f]+", rest):
                take(addr, rest, words, t_addr, t_size)
                addr = None
            else:
                blocks += 1
            continue
        m = re.match(r"^OBJD-T:\s*([0-9a-f]+)", line)
        if m and addr is not None:
            raw = bytes.fromhex(m.group(1))
            take(addr + pos, raw, words, t_addr, t_size)
            pos += len(raw)

    same = sum(1 for a, w in words.items() if w == data[t_off + a - t_addr:t_off + a - t_addr + 4])
    print("vendor image       : %s  (.text 0x%08x-0x%08x, file offset 0x%x)"
          % (elf_path, t_addr, t_addr + t_size - 1, t_off))
    print("QEMU in_asm log    : %s" % log_path)
    print("blocks translated  : %d in total (QEMU's own code, the shim and the vendor image)" % blocks)
    print("vendor instructions executed: %d distinct ARM instruction words inside the vendor .text" % len(words))
    print("words identical to the vendor file at the same address: %d of %d" % (same, len(words)))
    per = {}
    for a in words:
        nm = owner(a)
        per.setdefault(nm, []).append(a)
    print("vendor code that contains the executed instructions (instruction count, address range):")
    for nm, addrs in sorted(per.items(), key=lambda kv: (-len(kv[1]), min(kv[1]))):
        print("  %5d  %-26s 0x%08x-0x%08x" % (len(addrs), nm, min(addrs), max(addrs) + 3))
    task = next(f for f in sized if f[2] == "TaskUpdata")
    inside = [a for a in words if task[0] <= a < task[0] + task[1]]
    print("TaskUpdata (0x%08x, %d bytes = %d instruction words): %d distinct words executed"
          % (task[0], task[1], task[1] // 4, len(inside)))
    print("TaskUpdata call sites (address of the call instruction):")
    for a, what in SITES:
        print("  %s  0x%08x  %s" % ("yes" if a in words else "no ", a, what))


def take(addr, hexbytes, words, t_addr, t_size):
    raw = bytes.fromhex(hexbytes) if isinstance(hexbytes, str) else hexbytes
    for i in range(0, len(raw) - len(raw) % 4, 4):
        a = addr + i
        if t_addr <= a < t_addr + t_size:
            words[a] = raw[i:i + 4]


if __name__ == "__main__":
    main()
