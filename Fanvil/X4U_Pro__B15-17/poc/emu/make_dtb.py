#!/usr/bin/env python3
"""Extend the QEMU virt DTB with the 240x320 XRGB8888 simple-framebuffer XGUI opens (/dev/fb0).
Without it XGUI exits with "Failed to open dev : /dev/fb0" and nothing listens on TCP 80.
usage: make_dtb.py <out.dtb>      (needs libfdt.so.1 on the host)"""
import ctypes, struct, subprocess, sys, os
from pathlib import Path
out = Path(sys.argv[1]).resolve()
raw = out.with_suffix('.raw.dtb')
os.chdir(out.parent)
subprocess.run(['qemu-system-arm', '-M', 'virt,highmem=off,dumpdtb=' + str(raw), '-cpu', 'cortex-a15', '-m', '512',
                '-display', 'none', '-monitor', 'none', '-serial', 'none', '-device', 'virtio-rng-device',
                '-device', 'virtio-net-device,netdev=n0', '-netdev', 'user,id=n0,restrict=on'], check=True)
f = ctypes.CDLL('libfdt.so.1')
def fn(name, *types):
    fun = getattr(f, name); fun.argtypes = types; fun.restype = ctypes.c_int
    def call(*args):
        n = fun(*args)
        if n < 0: raise ValueError(name, n)
        return n
    return call
ptr, n, s = ctypes.c_void_p, ctypes.c_int, ctypes.c_char_p
op = fn('fdt_open_into', ptr, ptr, n); path = fn('fdt_path_offset', ptr, s)
add = fn('fdt_add_subnode', ptr, n, s); put = fn('fdt_setprop', ptr, n, s, ptr, n); pack = fn('fdt_pack', ptr)
buf = ctypes.create_string_buffer(raw.stat().st_size + 65536)
op(raw.read_bytes(), buf, len(buf))
def node(p, name): return add(buf, path(buf, p.encode()), name.encode())
def prop(nd, key, val):
    if isinstance(val, str): val = val.encode() + b'\0'
    elif isinstance(val, int): val = struct.pack('>I', val)
    put(buf, nd, key.encode(), val, len(val))
try: rm = path(buf, b'/reserved-memory')
except ValueError: rm = node('/', 'reserved-memory')
prop(rm, '#address-cells', 2); prop(rm, '#size-cells', 2); prop(rm, 'ranges', b'')
reg = struct.pack('>QQ', 0x5fe00000, 0x200000)
mem = node('/reserved-memory', 'framebuf@5fe00000'); prop(mem, 'reg', reg); prop(mem, 'no-map', b'')
chosen = path(buf, b'/chosen')
prop(chosen, '#address-cells', 2); prop(chosen, '#size-cells', 2); prop(chosen, 'ranges', b'')
fb = node('/chosen', 'framebuffer@5fe00000')
for key, val in [('compatible', 'simple-framebuffer'), ('reg', reg), ('width', 240), ('height', 320),
                 ('stride', 960), ('format', 'x8r8g8b8'), ('status', 'okay')]:
    prop(fb, key, val)
pack(buf)
size = struct.unpack_from('>I', buf, 4)[0]
out.write_bytes(buf.raw[:size])
raw.unlink()
print('simplefb DTB bytes', size, '->', out)
