from ctypes import CDLL, c_void_p, c_int, c_char_p, create_string_buffer, byref, string_at
import struct, sys
from pathlib import Path
f = CDLL('libfdt.so.1')
src = Path('_work/boot/imx8mp-olimex.dtb').read_bytes()
dt = create_string_buffer(len(src) + 32768)
assert f.fdt_open_into(src, dt, len(dt)) == 0
f.fdt_getprop.restype = c_void_p
def read(n, prop):
    size=c_int()
    data=f.fdt_getprop(dt,n,prop.encode(),byref(size))
    return None if not data else string_at(data, size.value)
def nodes():
    n = -1
    buf = create_string_buffer(512)
    while True:
        n=f.fdt_next_node(dt,n,None)
        if n<0: break
        assert f.fdt_get_path(dt,n,buf,len(buf))==0
        yield n,buf.value.decode()
def show():
    for n,path in nodes():
        print(path, ' '.join(k+'='+repr(v) for k in ('status','compatible','reg','bus-width','phy-mode','phy-handle','non-removable','no-1-8-v','cd-gpios','vmmc-supply') if (v:=read(n,k)) is not None))
def change(path, prop, value):
    n=f.fdt_path_offset(dt,path.encode())
    assert n>=0,path
    old=read(n,prop)
    if type(value) is int: value=struct.pack('>I',value)
    if type(value) is str: value=value.encode()+b'\0'
    if value is None:
        if old is None: return
        rc=f.fdt_delprop(dt,n,prop.encode())
    else: rc=f.fdt_setprop(dt,n,prop.encode(),value,len(value))
    assert rc==0,(path,prop,rc)
    print(path,prop,repr(old),'->',repr(value))
if sys.argv[1]=='list':
    show()
    sys.exit(0)

# Match the QEMU model. These adjustments affect only a derived DTB.
bus='/soc@0/bus@30800000/'
for p in [bus+'mmc@30b50000',bus+'spi@30bb0000',bus+'ethernet@30bf0000',
          '/soc@0/pcie@33800000','/soc@0/bus@32c00000/pcie-phy@32f00000',
          '/dsp@3b6e8000','/vpu_g1@38300000','/vpu_g2@38310000','/vpu_vc8000e@38320000',
          '/mix_gpu_ml','/gpu3d@38000000','/gpu2d@38008000']:
    change(p,'status','disabled')
mmc=bus+'mmc@30b60000'
change(mmc,'compatible','fsl,imx6sx-usdhc')
change(mmc,'bus-width',4)
change(mmc,'no-1-8-v',b'')
change(mmc,'max-frequency',25000000)
eth=bus+'ethernet@30be0000'
change(eth+'/mdio/ethernet-phy@7','reg',1)
change(eth,'local-mac-address',bytes.fromhex('525400123456'))
assert f.fdt_pack(dt)==0
Path('_work/evk.dtb').write_bytes(dt.raw[:struct.unpack_from('>I',dt.raw,4)[0]])

