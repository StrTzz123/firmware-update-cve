#!/usr/bin/env python3
"""Build annotated disassembly excerpts of /home/upgrade for the report (B05-07).

Every instruction line is a verbatim capstone line of the stripped vendor binary (address,
mnemonic, operands) at a real instruction boundary; PLT names come from .dynsym and literal
values from the word pool. Unselected instructions between the key lines are elided ("    ...").
Right-hand comments were added by hand.

usage: make_disasm_excerpts.py <rootfs/home/upgrade> <out_dir>
"""
import re
import subprocess
import sys
from pathlib import Path

PY = str(Path.home() / ".conda/envs/iotverify/bin/python")
TOOL = str(Path(__file__).resolve().parent / "b05_arm.py")
elf, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
HDR = "home/upgrade (V6.3.29, sha256 0557a355...897): stripped ARM ELF, runs as root, cwd /home"
NOISE_LIT = re.compile(r"\s*; \[r\d+=#0x(5c7[4-9a-f]\d|509[89ab]\d|4aaf0)\]")


def rows(lo, hi):
    r = subprocess.run([PY, TOOL, "dis", elf, hex(lo), hex(hi)], capture_output=True, text=True, check=True).stdout
    res = {}
    for line in r.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+(.*?)\s*(;.*)?$", line)
        if m:
            ins = re.sub(r"\s{2,}", "  ", m.group(2))
            com = NOISE_LIT.sub("", m.group(3) or "").rstrip()
            com = re.sub(r"\s{2,}", " ", com)
            res[int(m.group(1), 16)] = ins + ((" " + com) if com.strip("; ") else "")
    return res


def excerpt(name, title, addrs, notes, prelude=(), lo=0x9500, hi=0x4AB00):
    allrows = rows(lo, hi)
    lines = [HDR, title, ""] + list(prelude)
    prev = None
    for va in addrs:
        if va not in allrows:
            sys.exit("%#x is not an instruction boundary in the listing" % va)
        if prev is not None and va != prev + 4:
            lines.append("        ...")
        txt = "%8x:  %s" % (va, allrows[va])
        if va in notes:
            txt = "%-44s ; %s" % (txt, notes[va])
        lines.append(txt.rstrip())
        prev = va
    path = out / (name + ".txt")
    path.write_text("\n".join(lines) + "\n")
    print(path.name, len(lines), "lines, max width", max(len(x) for x in lines))


excerpt("1_init_tcpsocket",
        "init_tcpsocket() @ 0x9be8 (sole caller: main() @ 0x2de10): listening socket 0.0.0.0:5555",
        [0x9C04, 0x9C08, 0x9C0C, 0x9C10,
         0x9C74, 0x9C78, 0x9C7C, 0x9C98,
         0x9CE8,
         0x9D44, 0x9D5C],
        {0x9C04: "r0 = AF_INET (2)", 0x9C08: "r1 = SOCK_STREAM (1)", 0x9C0C: "r2 = 0",
         0x9C10: "socket(AF_INET, SOCK_STREAM, 0)",
         0x9C74: "sin_family = AF_INET",
         0x9C78: "literal 0x15b3 = 5555",
         0x9C7C: "sin_port = htons(5555)",
         0x9C98: "sin_addr.s_addr = 0 -> INADDR_ANY (0.0.0.0)",
         0x9CE8: "bind(fd, &sin, 16)",
         0x9D44: "listen(fd, 5)",
         0x9D5C: '"init socket succeed" (upgrade.c:408)'})

excerpt("2_unpack_download",
        "waiting() 0x1cf14 -> client thread 0x19144 -> unpack() 0xe5ec -> 'D' handler 0x10fd0",
        [0x1CF84,
         0x1940C, 0x19434, 0x1943C, 0x19440, 0x19444,
         0x19518, 0x19520, 0x19524,
         0xE954, 0xE958, 0xE95C, 0xE960, 0xE964,
         0x11044, 0x11064, 0x11068, 0x1106C, 0x1107C, 0x11088, 0x11090, 0x110A0, 0x110AC,
         0x111E0, 0x1136C, 0x11370, 0x11848, 0x11854, 0x1186C],
        {0x1CF84: "waiting(): connfd = accept(lsock, &cli, &len) [upgrade.c:6832]",
         0x1940C: "busy = 1: the only state; no account, token or challenge on this path",
         0x19434: "connfd",
         0x1943C: "length = 0x910",
         0x19440: "flags = MSG_WAITALL (0x100)",
         0x19444: "recv(connfd, buf, 0x910, MSG_WAITALL): fixed request block",
         0x19518: "r2 = word0 (byte 0 = command letter), r3 = word1 (size)",
         0x19520: "r1 = connfd",
         0x19524: "unpack(buf, connfd, cmd, size) -> dispatcher 0xe5ec",
         0xE954: "cmd = request byte 0",
         0xE958: "cmd - 'B' (0x42)",
         0xE95C: "20 command letters 'B'..'U'",
         0xE960: "switch (cmd): table @ 0xe968, 'D' (index 2) -> 0x10fd0",
         0xE964: "default -> 0x11ba0",
         0x11044: '"recv download request" [upgrade.c:2389] <- \'D\' handler',
         0x11064: "r3 = *(u32*)(buf+8)",
         0x11068: "the only field ever validated: must equal 1",
         0x1106C: "else reject",
         0x1107C: "r1 = buf+0x10 (srcfilename, client string)",
         0x11088: "strcat(dst, srcfilename): dst is an EMPTY buffer -> path verbatim",
         0x11090: "filesize = *(u32*)(buf+4)",
         0x110A0: "r1 = buf+0x110 (srcmd5, client string)",
         0x110AC: 'strcat(srcmd5buf, srcmd5): the "expected" digest is the client\'s',
         0x111E0: "mkdir_p(dst) (0xd41c, mkdir of every '/' component, no sanitising)",
         0x1136C: '"wb"',
         0x11370: 'fopen(dst, "wb"): create/truncate ANY path as root, cwd=/home',
         0x11848: "md5_verify(dst, srcmd5buf) @0xc198 <- the only check",
         0x11854: 'mismatch -> 0x119c0 "destfile md5 verify failed" + remove',
         0x1186C: '"md5 verify succeed" [upgrade.c:2504]'},
        prelude=("jump table @ 0xe968 (raw words): 'B'->0xf8f8 backup   'D'->0x10fd0 download   'Q'->0xf7d0",
                 "                              'R'->0x100f8 restore   'U'->0xe9b8 upload   others->0x11ba0", ""))

excerpt("3_md5_verify_flasher",
        "md5_verify() @ 0xc198 (only integrity gate) and mtd_upgrade_func() @ 0x148b8 (flasher trigger)",
        [0xC22C, 0xC268, 0xC26C, 0xC27C, 0xC2E0,
         0xC41C, 0xC424, 0xC430, 0xC43C,
         0x14A48, 0x14A54, 0x14A78, 0x14AAC, 0x14AB4, 0x14CC8, 0x14CD8],
        {0xC22C: '"/usr/bin/md5sum "',
         0xC268: "file = the client-supplied path",
         0xC26C: "strcat(cmd, file): also an unchecked shell command (popen)",
         0xC27C: 'popen(cmd, "r")',
         0xC2E0: "fread(destmd5, 1, 33, f)",
         0xC41C: "srcmd5 = argument = the client string",
         0xC424: "memcmp(md5sum(file), srcmd5, 33): the client vouches for itself",
         0xC430: "equal ->",
         0xC43C: 'return 0 == "md5 verify succeed": no signature, key or version check',
         0x14A48: "flasher thread polls every 2 s",
         0x14A54: 'access("/dev/onvif_upgrade_flag")',
         0x14A78: 'access("/dev/mtd_upgrade"): either file arms the flasher',
         0x14AAC: '"/bin/ls /dev/ | grep .img"',
         0x14AB4: "popen(...): every *.img in /dev is processed, no further check",
         0x14CC8: 'dir = "/dev/"',
         0x14CD8: 'strcat(dir, name): "../dev/poc_plain.img" -> /dev/poc_plain.img'})
