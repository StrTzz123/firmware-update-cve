#!/usr/bin/env python3
"""qemu-user driver for the vendor's own signature verifier (cnMatrix EX 5.0.3-r4, B11-07).

Scratch copy of ISS.exe in which ONLY (1) the ELF entry point and (2) the bodies of the CLI
helpers CliReadPassword (0x0089d638, 604 B), CliGetChar (0x0089d894, 368 B) and CliChangePath
(0x0089da04, 768 B) - none of them used by the driver - are replaced by a small driver that
mirrors the key-loading sequence of `agentImageUnpack` (BIO_new_file -> PEM_read_bio_X509 ->
X509_get_pubkey, twice on the same BIO) and then calls the unmodified vendor function

    verifyImageFileSignature(const char *image_path, EVP_PKEY *pkey,
                             const unsigned char *sig, int siglen)   @ 0x01ac9d58

with the 1st and the 2nd certificate found in the given certificate file.  Everything else
(OpenSSL 1.1 statically linked into ISS.exe: BIO/PEM/X509/EVP, the stat/FileOpen/FileRead
hashing loop) is the vendor's original code.  The driver prints a few diagnostics of its own
(pkey non-NULL, OpenSSL init return) so that a failure cannot be mistaken for a rejection.

usage: make_verify_harness.py <original ISS.exe> <patched ISS.exe>
  guest argv: ISS.exe <cert_file> <image_file> <signature_file>
"""
import struct
import sys

from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_LITTLE_ENDIAN

BASE = 0x10000                  # first PT_LOAD: file offset = vaddr - 0x10000
REGION = 0x0089D638             # CliReadPassword body, then CliGetChar, CliChangePath
REGION_LEN = 604 + 368 + 768
SIGBUF = 0x05B00000             # inside .bss (0x03d94158..0x05b4ecc4)
INIT_OPTS = 0x4 | 0x8           # OPENSSL_INIT_ADD_ALL_CIPHERS | OPENSSL_INIT_ADD_ALL_DIGESTS

# Strings and pointer words are laid out first with absolute addresses computed here
# (keystone cannot resolve `label + n` expressions); the driver code follows.
STRINGS = [
    ("s_r", b"r"),
    ("s_siglen", b"read(image.sign) = "),
    ("s_init", b"OPENSSL_init_crypto(ADD_ALL_CIPHERS|ADD_ALL_DIGESTS) = "),
    ("s_pkey1", b"X509_get_pubkey(1st certificate) != NULL = "),
    ("s_pkey2", b"X509_get_pubkey(2nd certificate) != NULL = "),
    ("s_ctx", b"EVP_MD_CTX_new() != NULL = "),
    ("s_dvinit", b"EVP_DigestVerifyInit(ctx, NULL, EVP_sha256(), NULL, key#1) = "),
    ("s_stat", b"vendor stat() wrapper (0x02754a78 -> __xstat(3, path, buf)) returned zero = "),
    ("s_stsize", b"st_size low word returned by the wrapper buffer (0 = not filled) = "),
    ("s_key1", b"verifyImageFileSignature(image, key#1 = 1st certificate in image.crt) = "),
    ("s_key2", b"verifyImageFileSignature(image, key#2 = 2nd certificate in image.crt) = "),
    ("s_nokey2", b"(no 2nd certificate in image.crt: key#2 = NULL, not tried)\n"),
]
POINTERS = [
    ("p_sigbuf", SIGBUF), ("p_scratch", SIGBUF + 0x200),
    ("p_verify", 0x01AC9D58), ("p_bionew", 0x02668EFC), ("p_pem", 0x026B9398),
    ("p_getpk", 0x026D98C0), ("p_init", 0x026A2618), ("p_ctxnew", 0x02692874),
    ("p_sha256", 0x0269BB8C), ("p_dvinit", 0x0269BDA0), ("p_stat", 0x02754A78),
]

CODE = r"""
    // ---- entry: [sp]=argc, [sp+4]=argv[0], [sp+8]=argv[1](cert), [sp+12]=argv[2](image), [sp+16]=argv[3](sig)
    push  {r4, r5, r6, r7, r8, r9, lr}
    ldr   r4, [sp, #0x24]        // cert file
    ldr   r6, [sp, #0x2c]        // signature file
    mov   r0, #INIT_OPTS
    mov   r1, #0
    ldr   r3, p_init             // OPENSSL_init_crypto(ADD_ALL_CIPHERS|ADD_ALL_DIGESTS, NULL)
    blx   r3
    mov   r1, r0
    ldr   r0, p_s_init
    bl    v_print                // "... = 1/0"
    mov   r0, r6
    mov   r1, #0
    mov   r7, #5
    svc   #0                     // open(sig, O_RDONLY)
    ldr   r1, p_sigbuf
    mov   r2, #512
    mov   r7, #3
    svc   #0                     // read(fd, sigbuf, 512)
    mov   r8, r0                 // siglen
    ldr   r1, p_scratch
    mov   r3, #48                // siglen as 3 hex digits (512 = 0x200)
    strb  r3, [r1]
    mov   r3, #120               // 'x'
    strb  r3, [r1, #1]
    mov   r2, r8, lsr #8
    and   r2, r2, #15
    add   r2, r2, #48
    cmp   r2, #58
    addgt r2, r2, #7
    strb  r2, [r1, #2]
    mov   r2, r8, lsr #4
    and   r2, r2, #15
    add   r2, r2, #48
    cmp   r2, #58
    addgt r2, r2, #7
    strb  r2, [r1, #3]
    and   r2, r8, #15
    add   r2, r2, #48
    cmp   r2, #58
    addgt r2, r2, #7
    strb  r2, [r1, #4]
    mov   r3, #10
    strb  r3, [r1, #5]
    ldr   r0, p_s_siglen
    mov   r1, #-1
    bl    v_print
    mov   r0, #1                 // write(1, "0x200\n", 6)
    ldr   r1, p_scratch
    mov   r2, #6
    mov   r7, #4
    svc   #0
    mov   r0, r4
    ldr   r1, p_r
    ldr   r3, p_bionew           // BIO_new_file(cert, "r")
    blx   r3
    mov   r4, r0
    mov   r0, r4
    mov   r1, #0
    mov   r2, #0
    mov   r3, #0
    ldr   ip, p_pem              // PEM_read_bio_X509(bio, NULL, NULL, NULL)  -> 1st certificate
    blx   ip
    ldr   r3, p_getpk            // X509_get_pubkey
    blx   r3
    mov   r5, r0                 // key#1
    mov   r1, r5
    ldr   r0, p_s_pkey1
    bl    v_print                // "... != NULL = 1/0"
    ldr   r3, p_ctxnew           // --- diagnostics: the two first steps of verifyImageFileSignature
    blx   r3
    mov   r9, r0                 // ctx (r9 is callee-saved; v_print clobbers r7)
    mov   r1, r9
    ldr   r0, p_s_ctx
    bl    v_print                // "EVP_MD_CTX_new() != NULL = 1/0"
    ldr   r3, p_sha256
    blx   r3
    mov   r2, r0
    mov   r0, r9
    mov   r1, #0
    mov   r3, #0
    str   r5, [sp]               // 5th argument: pkey
    ldr   ip, p_dvinit
    blx   ip
    mov   r1, r0
    ldr   r0, p_s_dvinit
    bl    v_print                // "EVP_DigestVerifyInit(...) = 1/0"
    mov   r0, r4
    mov   r1, #0
    mov   r2, #0
    mov   r3, #0
    ldr   ip, p_pem              // PEM_read_bio_X509(bio, ...)                 -> 2nd certificate (optional)
    blx   ip
    cmp   r0, #0
    moveq r6, #0
    beq   v_chk_stat
    ldr   r3, p_getpk
    blx   r3
    mov   r6, r0                 // key#2
    mov   r1, r6
    ldr   r0, p_s_pkey2
    bl    v_print                // "... != NULL = 1/0"
v_chk_stat:
    ldr   r0, [sp, #0x28]        // --- diagnostics: the stat() the vendor verifier performs first
    ldr   r1, p_scratch          // buffer for struct stat (use SIGBUF+0x400)
    add   r1, r1, #0x400
    ldr   r3, p_stat
    blx   r3
    cmp   r0, #0
    moveq r1, #1
    movne r1, #0
    ldr   r0, p_s_stat
    bl    v_print                // "... returned zero = 1/0"
    ldr   r0, p_scratch
    add   r0, r0, #0x400
    add   r0, r0, #44            // ARM struct stat: st_size at offset 44
    ldr   r2, [r0]
    and   r2, r2, #15
    mov   r1, r2
    ldr   r0, p_s_stsize
    bl    v_print                // low nibble of st_size (36339948 = 0x...0C -> 12 -> prints nothing if >9)
v_verify1:
    ldr   r0, [sp, #0x28]        // image path
    mov   r1, r5
    ldr   r2, p_sigbuf
    mov   r3, r8
    ldr   ip, p_verify           // verifyImageFileSignature(image, key#1, sig, siglen)
    blx   ip
    mov   r1, r0
    ldr   r0, p_s_key1
    bl    v_print
    cmp   r6, #0
    beq   v_nokey2
    ldr   r0, [sp, #0x28]
    mov   r1, r6
    ldr   r2, p_sigbuf
    mov   r3, r8
    ldr   ip, p_verify           // verifyImageFileSignature(image, key#2, sig, siglen)
    blx   ip
    mov   r1, r0
    ldr   r0, p_s_key2
    bl    v_print
    b     v_exit
v_nokey2:
    ldr   r0, p_s_nokey2
    mov   r1, #-1
    bl    v_print
v_exit:
    mov   r0, #0
    mov   r7, #1
    svc   #0
    pop   {r4, r5, r6, r7, r8, r9, pc}

    // ---- v_print(r0 = NUL-terminated label, r1 = value 0..9 appended, negative = nothing) ----
v_print:
    push  {r4, lr}
    mov   r4, r1
    mov   r1, r0
    mov   r2, #0
vp_len:
    ldrb  r3, [r1, r2]
    cmp   r3, #0
    beq   vp_out
    add   r2, r2, #1
    b     vp_len
vp_out:
    mov   r0, #1
    mov   r7, #4                 // write(1, label, len)
    svc   #0
    cmp   r4, #0
    blt   vp_done
    ldr   r1, p_scratch          // scratch bytes for "<digit>\n" (NOT the signature buffer)
    cmp   r4, #1
    movhi r4, #1                 // pointers print as 1, NULL as 0
    add   r4, r4, #48
    strb  r4, [r1]
    mov   r3, #10
    strb  r3, [r1, #1]
    mov   r0, #1
    mov   r2, #2
    mov   r7, #4                 // write(1, "digit\n", 2)
    svc   #0
vp_done:
    pop   {r4, pc}
"""


def build_driver():
    data, addr = [], REGION
    str_addr = {}
    for name, text in STRINGS:
        str_addr[name] = addr
        data.append('%s: .asciz "%s"' % (name, text.decode().replace("\n", "\\n")))
        addr += len(text) + 1
    pad = (-addr) % 4               # keystone does not auto-align .word after strings
    data.append(".byte " + ", ".join(["0"] * pad) if pad else "// no padding")
    addr += pad
    ptrs = [("p_r", str_addr["s_r"])] + [
        ("p_" + n, str_addr[n]) for n, _ in STRINGS[1:]] + POINTERS
    for name, val in ptrs:
        data.append("%s: .word 0x%08x" % (name, val))
    return "\n".join(data) + "\n" + CODE.replace("#INIT_OPTS", "#0x%x" % INIT_OPTS), (addr - REGION) + 4 * len(ptrs)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = bytearray(open(src, "rb").read())
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM + KS_MODE_LITTLE_ENDIAN)
    source, data_len = build_driver()
    enc, cnt = ks.asm(source, REGION)             # data first, then the driver code
    code = bytes(enc)
    # the code must start right after the data block: first insn `push {r4-r9, lr}` = e92d43f0
    assert code[data_len:data_len + 4] == bytes.fromhex("f0432de9"), "data/code layout mismatch"
    assert cnt > 100 and len(code) <= REGION_LEN, "driver malformed or too large: %d bytes, %d insns" % (len(code), cnt)
    code_addr = REGION + data_len
    o = REGION - BASE
    old = bytes(d[o:o + 8])
    d[o:o + len(code)] = code
    assert struct.unpack_from("<I", d, 0x18)[0] == 0x005054DC
    d[0x18:0x1C] = struct.pack("<I", code_addr)
    open(dst, "wb").write(d)
    print("driver: %d bytes (data %d at 0x%08x + code %d at 0x%08x, file 0x%08x), replacing the bodies of"
          " CliReadPassword/CliGetChar/CliChangePath (were %s ...)" % (len(code), data_len, REGION, len(code) - data_len, code_addr, o, old.hex()))
    print("ELF e_entry 0x005054dc -> 0x%08x" % code_addr)


if __name__ == "__main__":
    main()
