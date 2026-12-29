"""Add an unconnected GPIO SPI bus to the QEMU virt device tree. No vendor protocol is emulated."""
import ctypes as c, struct, pathlib, os
w=pathlib.Path(os.environ['LAB'])/'_work'
lib=c.CDLL("libfdt.so.1")
buf=c.create_string_buffer((w/'virt.dtb').read_bytes())
def valid(i):
    if i<0: raise ValueError(i)
    return i
def node(parent,name):
    return valid(lib.fdt_add_subnode(buf,parent,name.encode()))
def prop(n,k,data):
    if isinstance(data,str): data=data.encode()+b'\0'
    if isinstance(data,list): data=struct.pack('>'+len(data)*'I',*data)
    valid(lib.fdt_setprop(buf,n,k.encode(),data,len(data)))
gpio=valid(lib.fdt_path_offset(buf,b'/pl061@9030000'))
handle=lib.fdt_get_phandle(buf,gpio)
assert handle>0
print('virt PL061 phandle',handle)
spi=node(0,'spi-gpio')
prop(spi,'compatible','spi-gpio')
prop(spi,'#address-cells',[1])
prop(spi,'#size-cells',[0])
prop(spi,'num-chipselects',[1])
for name,pin,flags in [('sck',0,0),('mosi',1,0),('miso',2,0),('cs',4,1)]:
    prop(spi,name+'-gpios',[handle,pin,flags])
dev=node(spi,'spidev@0')
prop(dev,'compatible','rohm,dh2228fv')
prop(dev,'reg',[0])
prop(dev,'spi-max-frequency',[1000000])
valid(lib.fdt_pack(buf))
size=struct.unpack('>I',buf.raw[4:8])[0]
(w/'spi.dtb').write_bytes(buf.raw[:size])
print('dtb size',size)
