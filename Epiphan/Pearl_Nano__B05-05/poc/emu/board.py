"""Device tree for QEMU: keep only the X3 nodes the xlnx-zcu102 machine implements (same as emulation_evidence/board.py)."""
"""Use the subset of the X3 tree backed by the QEMU ZynqMP machine."""
from fit import *
def emit(nodes):
    strings=bytearray()
    ids={}
    buf=bytearray()
    def put(data):
        buf.extend(data)
        buf.extend(b'\0'*(-len(buf)%4))
    def add(node):
        put(word(1))
        put(node.rsplit('/',1)[-1].encode()+b'\0')
        for prop,value in nodes[node].items():
            if prop not in ids:
                ids[prop]=len(strings)
                strings.extend(prop.encode()+b'\0')
            put(word(3)+word(len(value))+word(ids[prop]))
            put(value)
        for child in nodes:
            if child and child.rsplit('/',1)[0]==node: add(child)
        put(word(2))
    add('')
    put(word(9))
    start=56
    hdr=struct.pack('>10I',0xd00dfeed,start+len(buf)+len(strings),start,start+len(buf),40,17,16,0,len(strings),len(buf))
    return hdr+bytes(16)+buf+strings
orig=tree((W/'original.dtb').read_bytes())
uart='/amba/serial@ff000000'
mmc='/amba/mmc@ff160000'
gem='/amba/ethernet@ff0b0000'
t={k:p.copy() for k,p in orig.items() if k in ('','/cpus','/psci','/timer','/amba','/chosen','/aliases','/memory',uart,mmc,gem,'/amba/rtc@ffa60000') or k.startswith(('/cpus/cpu@','/amba_apu@0'))}
for p in t.values():
    for key in ('clocks','operating-points-v2','cpu-idle-states','power-domains','iommus','nvmem-cells','nvmem-cell-names','xlnx,mio_bank'): p.pop(key,None)
def fixed(mhz):
    handle=word(0x1000+mhz)
    t[f'/clock-{mhz}']={'compatible':b'fixed-clock\0','#clock-cells':word(0),'clock-frequency':word(mhz*1000000),'phandle':handle}
    return handle
c50,c100,c125,c200=map(fixed,(50,100,125,200))
t[uart]['clocks']=c100+c100
t[mmc].update({'compatible':b'arasan,sdhci-8.9a\0','clocks':c50+c100,'clock-frequency':word(50000000),'bus-width':word(4),'non-removable':b''})
t[gem].update({'status':b'okay\0','clocks':c100+c100+c125+c125+c200,'phy-mode':b'rgmii-id\0','local-mac-address':bytes.fromhex('525400050505')})
t['/aliases']={'serial0':uart.encode()+b'\0','ethernet0':gem.encode()+b'\0','mmc0':mmc.encode()+b'\0'}
t['/chosen'].pop('bootargs',None)
if "slow" in __import__("sys").argv: t[mmc].update({"max-frequency":word(25000000), "sdhci-caps-mask":word(7)+word(0x200000)})
if "observe" in __import__("sys").argv:
    tty1="/amba/serial@ff010000"
    t[tty1]=t[uart].copy()
    for key in ("reg","interrupts","phandle"): t[tty1][key]=orig[tty1][key]
    t[tty1]["port-number"]=word(1)
    t["/aliases"]["serial1"]=tty1.encode()+b"\0"
d=emit(t)
assert tree(d)==t
(W/'qemu.dtb').write_bytes(d)
show(t)
