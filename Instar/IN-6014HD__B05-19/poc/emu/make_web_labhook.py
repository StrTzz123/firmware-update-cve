#!/usr/bin/env python3
"""Lab hook that lets the vendor web server of INSTAR IN-6014HD ipc_server start in QEMU (B05-19).

HI_Media_Init @0x3a284 (file offset 0x32284) fails without the camera media SDK / kernel drivers
("HI_Media_SDKInit: HI_SDK_Init() error!" ... "workthread: websvr start failed!"), and HI_Websvr_Init
aborts before mongoose is started.  In a SCRATCH COPY the first two instructions of HI_Media_Init
(`push {r4, lr}`) are replaced by `mov r0, #0 ; bx lr`, so that HI_Websvr_Init goes on to start the
HTTP server.  Everything else - mongoose, the multipart parser, upgrade.cgi, check@0x29dc4,
verify@0x29cfc, the installer dispatch - is the vendor's unmodified code.

usage: make_web_labhook.py <original ipc_server> <out copy>
"""
import struct
import sys

BASE = 0x8000
MEDIA_INIT = 0x3A284
HOOK = bytes.fromhex("0000a0e3") + bytes.fromhex("1eff2fe1")   # mov r0,#0 ; bx lr

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    orig = open(sys.argv[1], "rb").read()
    off = MEDIA_INIT - BASE
    assert orig[off:off + 4] == bytes.fromhex("10402de9"), "expected `push {r4, lr}` at HI_Media_Init"
    assert struct.unpack_from("<I", orig, 0x18)[0] == 0xB538
    data = bytearray(orig)
    data[off:off + 8] = HOOK
    diff = [i for i in range(len(orig)) if orig[i] != data[i]]
    assert diff and min(diff) >= off and max(diff) < off + 8
    with open(sys.argv[2], "wb") as f:          # written only once, after the copy is complete
        f.write(data)
    print("lab hook: HI_Media_Init@0x3a284 -> mov r0,#0 ; bx lr; %d bytes changed at file offsets %s"
          % (len(diff), ",".join("%#x" % i for i in diff)))
