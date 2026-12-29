"""Give virt the firmware's model property only. Keep QEMU hardware descriptions."""
import ctypes as c
from pathlib import Path
import sys
f = c.CDLL("libfdt.so.1")
w = Path('_work')
dt = (w/'virt.dtb').read_bytes()
b = c.create_string_buffer(dt, len(dt)+4096)
assert f.fdt_open_into(b, b, len(b)) == 0
f.fdt_getprop.restype = c.c_char_p
def get(node, prop):
    return f.fdt_getprop(b, node, prop, None)
print("virt original model", get(0,b'model'))
print("virt compatible", get(0,b'compatible'))
model = b'SNR-AP622-I\0'
assert f.fdt_setprop(b, 0, b'model', model, len(model)) == 0
print('model in test', get(0,b'model'))
print('PL011', [get(f.fdt_path_offset(b, p),b'compatible') for p in (b'/pl011@9000000',b'/pl011@9040000')])
assert f.fdt_pack(b) == 0
(w/'board.dtb').write_bytes(b.raw[:int.from_bytes(b.raw[4:8],'big')])
