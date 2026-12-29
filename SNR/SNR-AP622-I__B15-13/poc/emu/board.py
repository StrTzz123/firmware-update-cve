"""Give QEMU virt the firmware's DT model property only (recipe from emulation_evidence/board.py)."""
import ctypes as c
from pathlib import Path
import sys
w = Path(sys.argv[1])
f = c.CDLL("libfdt.so.1")
dt = (w / 'virt.dtb').read_bytes()
b = c.create_string_buffer(dt, len(dt) + 4096)
assert f.fdt_open_into(b, b, len(b)) == 0
f.fdt_getprop.restype = c.c_char_p
def get(node, prop):
    return f.fdt_getprop(b, node, prop, None)
print("virt original model", get(0, b'model'))
model = b'SNR-AP622-I\0'
assert f.fdt_setprop(b, 0, b'model', model, len(model)) == 0
print('model in test', get(0, b'model'))
assert f.fdt_pack(b) == 0
(w / 'board.dtb').write_bytes(b.raw[:int.from_bytes(b.raw[4:8], 'big')])
