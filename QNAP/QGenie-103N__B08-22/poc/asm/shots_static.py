#!/usr/bin/env python3
"""render the three static screenshots (image/1..3.png) with tools/shot/shot.py; every instruction line is taken
verbatim from the capstone listings in _work/g (asm_*.txt, httpd_dispatch.txt) made by _work/gtools/mdis.py"""
import json, subprocess, sys, hashlib
from pathlib import Path
RD = Path("/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/QNAP/QGenie-103N__B08-22")
G = RD / "poc" / "asm"   # the archived capstone listings (asm_*.txt renamed <name>_0x....txt)
SHOT = "/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py"
md5 = lambda p: {"usr/sbin/httpd": "1d01afa8673df581a24592d33785668b", "sbin/mtd": "4bf7314f73e1eed05ef1d3392ab99cbe", "usr/sbin/ezpup": "e2b6562a1a941219e062c9f392f2cc40"}[p]


def listing(name):
    d = {}
    for line in (G / name).read_text().splitlines()[1:]:
        if ":" in line and line.strip()[:1] in "0123456789abcdef":
            a, rest = line.split(":", 1)
            d[a.strip()] = rest.split("#")[0].rstrip()
    return d


def take(lst, addr, note=None):
    line = "  %s: %s" % (addr, lst[addr])
    if note:
        line += "    ; " + note
    return [line]


def pick(lines, keys):
    return [i for i, l in enumerate(lines, 1) if any(k in l for k in keys)]


def shot(n, title, lines, hl):
    out = RD / "image" / ("%d.png" % n)
    spec = {"output": str(out), "lang": "text", "start_line": 1, "hl_lines": hl, "title": title, "code": "\n".join(lines) + "\n"}
    sp = RD / "poc" / "asm" / ("spec%d.json" % n)
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, SHOT, str(sp)], capture_output=True, text=True)
    print(n, r.returncode, r.stdout[-300:], r.stderr[-600:])


H = listing("httpd_0x40ddcc_dispatcher.txt")
L = []  # ---- image 1
L += ["; usr/sbin/httpd  (md5 %s)  mime_handlers[] @ 0x47a1e0, 24-byte entries" % md5("usr/sbin/httpd")]
L += ["; { pattern, mime, no_cache, input (+0x0c), output (+0x10), auth (+0x14) }   (raw words of the ELF, names resolved)"]
L += ["  @0x47a1f8  '**.asp'        +0x0c=0x00000000              +0x10=0x0040c294 do_ej             +0x14=0x00000000"]
L += ["  @0x47a2d0  'apply.cgi*'    +0x0c=0x00416100 do_apply_post +0x10=0x00419128 (output)          +0x14=0x00000000"]
L += ["  @0x47a2e8  'reboot.cgi*'   +0x0c=0x00416100 do_apply_post +0x10=0x00410290 (output)         +0x14=0x004114a4   ; <- auth hook"]
L += ["  @0x47a360  'upgrade.cgi*'  +0x0c=0x00427738 do_upgrade_post +0x10=0x00427a1c (output)      +0x14=0x00000000   ; <- NO auth hook"]
L += [""]
L += ["; request dispatcher (handle_request), 0x40ddcc - capstone listing"]
L += take(H, "40dde0", "$s6 = the matching mime_handlers entry, +0x14 = auth hook")
L += take(H, "40dde4", "auth hook == NULL -> jump over the whole authentication block")
L += take(H, "40ddfc", "(reached only by entries that have a hook)")
L += ["      ...          ; authentication block: hook(), session cookie 'auth' = base64(user:passwd) -> auth_state"]
L += take(H, "40e054", "GOT -> auth_state")
L += take(H, "40e058", "not authenticated -> login page below")
L += take(H, "40e05c")
L += take(H, "40e08c", "GOT -> mime_handlers")
L += take(H, "40e0a0", "\"login.asp\"")
L += take(H, "40e0bc", "$s1 = \"login.asp\" (page served instead of the requested one)")
L += take(H, "40e0c0", "<- upgrade.cgi* enters HERE (0x40dde4 taken); GOT -> post")
L += take(H, "40e0cc")
L += take(H, "40e0d0", "\"POST\"")
L += take(H, "40e0ec", "+0x0c = input handler of the entry")
L += take(H, "40e0f0")
L += take(H, "40e104", "do_upgrade_post(file, stream, len, boundary)  - no credential was ever checked")
shot(1, "usr/sbin/httpd: mime_handlers[] entry of 'upgrade.cgi*' and request dispatcher 0x40dde0-0xe104 (auth hook = NULL)", L,
     pick(L, ["@0x47a2e8", "@0x47a360", "40dde4:", "40e0bc:", "40e0c0:", "40e104:"]))
M = listing("mtd_main_0x401a98.txt"); C = listing("mtd_image_check_0x4016c0.txt"); V = listing("mtd_image_verify_0x400d40.txt")
L = []  # ---- image 2
L += ["; sbin/mtd  (md5 %s)" % md5("sbin/mtd")]
L += ["; main() 0x401a98, command 'write - linux'  (ezpup: popen(\"mtd write - linux\", \"w\"))"]
L += take(M, "401cf4", "GOT -> strcmp")
L += take(M, "401cf8", "\"linux\"")
L += take(M, "401cfc")
L += take(M, "401d04", "partition != \"linux\" (e.g. Bootloader): image_check() is NOT called")
L += take(M, "401d0c", "GOT -> image_check (0x4016c0)")
L += take(M, "401d14")
L += take(M, "401d58", "GOT -> mtd_check ... then unlock / erase / write below")
L += [""]
L += ["; main(), command 'verify -'  (ezpup: popen(\"mtd verify - > /tmp/mtd.verify\", \"w\"))"]
L += take(M, "401e94", "GOT -> image_verify (0x400d40)")
L += take(M, "401e98")
L += take(M, "401ea4", "CRC-32 of the payload matches ->")
L += take(M, "401eb4", "\"verify:ok\"  (the only thing ezpup compares against)")
L += take(M, "401ec8")
L += take(M, "401ecc", "printf(\"verify:failed\"), then exit(1)")
L += [""]
L += ["; image_check(fd, \"linux\")  0x4016c0 - integrity = CRC-32, binding = plain strings from nvram; no signature, no key"]
L += take(C, "401754", "ih_magic (header +0) must be the legacy uImage magic 0x27051956:")
L += take(C, "401760", "equal -> continue; else \"Bad fih header due to UBoot magic number.\", exit(1)")
L += take(C, "401794", "header CRC field (+4) cleared, then crc32(0, header, 0x40) vs. the stored value (+4)")
L += take(C, "401798")
L += take(C, "401844", "header[8]  == first char of nvram prod_supercat / prod_cat  (category)")
L += take(C, "401848")
L += take(C, "4018b0", "header[9]  == first char of nvram prod_subcat  (subcategory)")
L += take(C, "4018b4")
L += take(C, "4018d4", "header[10] >> 4 / & 0xf, header[11] >> 4 = major.minor.subminor (never compared with the running version)")
L += take(C, "401904", "strchr(header + 0x20, '&'): text after '&' = platform")
L += take(C, "40194c", "GOT -> strcmp(platform_in_header, nvram_get(\"platform\"))")
L += take(C, "401a2c", "header[0x0c] (size) + 0x40 <= partition size")
L += [""]
L += ["; image_verify(fd)  0x400d40 - CRC-32 (libshared.so) over the payload, compared with header +0x18"]
L += take(V, "400e1c", "GOT -> crc32")
L += take(V, "400e28")
L += take(V, "400e94", "GOT -> system(\"touch /tmp/fw_incorrect\")")
L += take(V, "400e98")
shot(2, "sbin/mtd: 'write - linux' / 'verify -' (main 0x401a98), image_check 0x4016c0, image_verify 0x400d40 - CRC-32 and strings only", L,
     pick(L, ["401d04:", "401d0c:", "401eb4:", "401754:", "401760:", "401798:", "401844:", "4018b0:", "40194c:", "401a2c:", "400e1c:"]))
E = listing("ezpup_decode_0x401500.txt"); EM = listing("ezpup_main_0x40195c.txt")
L = []  # ---- image 3
L += ["; usr/sbin/ezpup  (md5 %s)" % md5("usr/sbin/ezpup")]
L += ["; decode(FILE *in, FILE *out)  0x401500 - the 'encryption' of an update file: 3DES-CTR with a key derived from a constant"]
L += take(E, "401530", "GOT -> find_cipher")
L += take(E, "401538", "\"3des\"")
L += take(E, "401540")
L += take(E, "401574", "GOT -> find_hash")
L += take(E, "40157c", "\"sha256\"")
L += take(E, "401578")
L += take(E, "401630", "GOT -> strcpy")
L += take(E, "401634", "source = 0x409214: 16 fixed bytes c3 cf 60 41 15 8c bd c3 40 1b 69 97 7c 46 0f 12 (in every image)")
L += take(E, "401638")
L += take(E, "401648", "GOT -> strlen")
L += take(E, "401650")
L += take(E, "401660", "GOT -> hash_memory: SHA-256(constant, strlen) -> 32 bytes")
L += take(E, "401678")
L += take(E, "4016bc", "GOT -> fread(IV, 1, 8, in): the first 8 file bytes are the CTR IV")
L += take(E, "4016d0")
L += take(E, "4016f8", "GOT -> ctr_start(cipher = 3des, IV, key = SHA-256(constant)[:24])")
L += take(E, "401714")
L += take(E, "401784", "GOT -> ctr_decrypt over the rest of the file -> written to the pipe")
L += [""]
L += ["; main() 0x40195c  - file mode: /usr/sbin/ezpup <file>  (called by /usr/sbin/upgraded)"]
L += take(EM, "4019fc", "\"mtd verify - > %s\"")
L += take(EM, "401a0c", "\"/tmp/mtd.verify\"")
L += take(EM, "401a14", "GOT -> popen")
L += take(EM, "401a1c", "popen(cmd, \"w\"), then decode(f, pipe)")
L += take(EM, "401af0", "GOT -> strcmp(fgets(line), \"verify:ok\")")
L += take(EM, "401af8")
L += take(EM, "401b14", "\"Image file verify fail\" -> exit(-1); no 'mtd write' in that case")
L += take(EM, "401b58", "\"mtd write - %s\"")
L += take(EM, "401b5c", "\"linux\"")
L += take(EM, "401b60")
L += take(EM, "401b74", "GOT -> popen")
L += take(EM, "401b88", "popen(\"mtd write - linux\", \"w\"), then decode(f, pipe) a second time")
L += take(EM, "401b8c", "\"w\"")
shot(3, "usr/sbin/ezpup: decode() 0x401500 (3DES-CTR, key = SHA-256 of a hard-coded 16-byte constant) and main() 0x40195c", L,
     pick(L, ["401538:", "40157c:", "401634:", "401660:", "4016bc:", "4016f8:", "4019fc:", "401a0c:", "401b14:", "401b58:", "401b5c:"]))
