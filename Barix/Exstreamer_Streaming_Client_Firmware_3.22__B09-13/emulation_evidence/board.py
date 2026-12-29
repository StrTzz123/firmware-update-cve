"""Local diagnostic peripheral adapter. Only connects to this run's QEMU Unix socket.
Serve an EEPROM read byte in BL where the low-level receiver hands it to its caller.
Mirror the guest's own timer ISR into IRQ0; no instruction patches or PC changes.
"""
import socket,struct,time
from pathlib import Path
def exercise(sockpath,mode,config,d,op,hmp,variant):
    # (code base, EEPROM byte receive, STI following timer initialization)
    base,recv,timer={'stream':(0x10000,0x71a2,0x7e67),'rupdate':(0x10000,0x2d82,0x3a47),
                     'ram':(0x30000,0x40fa,0x4ace)}[mode]
    chain=variant=='chain'
    if chain: base=0xc0000
    dma=variant in ('dma','pic','flash','web','final','chain')
    net=variant in ('net','lan') or dma
    enable,rx,ring=(0x7a6d,0x7ad0,0xcb0) if mode=='stream' else (0x364d,0x36b0,0x1400)
    nic=0x7913 if mode=='stream' else 0x34f3
    ee=bytearray(2048)
    ee[8:8+len(config)]=config
    mac=bytes.fromhex('025400090d01')  # synthetic locally administered NIC
    s=sum(mac)&255
    ee[:8]=mac+bytes([s,255-s])
    if variant=='board':
        s=sum(ee[8:126])&255
        ee[126:128]=bytes([s,255-s])  # model the first Setup record as stored by a device
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as g,(d/'board.log').open('w') as log:
        def note(*a): print(*a,file=log,flush=True)
        g.settimeout(3)
        g.connect(str(sockpath))
        f=g.makefile('rb',buffering=0)
        def send(cmd):
            body=cmd.encode('ascii')
            g.sendall(b'$'+body+b'#'+('%02x'%(sum(body)&255)).encode())
            ack=f.read(1)
            if ack!=b'+': raise ValueError((cmd,ack))
        def read():
            if f.read(1)!=b'$': raise ValueError('bad frame')
            msg=bytearray()
            while True:
                b=f.read(1)
                if b==b'#': break
                if not b: raise EOFError
                msg+=b
            if int(f.read(2),16)!=sum(msg)&255: raise ValueError('packet checksum')
            g.sendall(b'+')
            return msg.decode('ascii')
        def request(cmd):
            send(cmd); return read()
        def ok(cmd):
            ans=request(cmd)
            if ans!='OK': raise ValueError((cmd,ans))
        def reg(num):
            v=request('p%x'%num)
            return int.from_bytes(bytes.fromhex(v),'little')
        def bp(addr,on):
            ok(('%s1,%x,1'%('Z' if on else 'z',base+addr)))
        note('Read-only synthetic EEPROM, setup at +8, local test MAC 02:54:00:09:0d:01, profile',variant)
        note('QEMU stop', request('?'))
        assert request('qXfer:features:read:target.xml:0,400')[0] in 'lm'
        cold=variant in ('cold','released','alias','chain')
        if cold:
            coldpts={0xfff3:0xfffffff3,0x119:0x80119,0x134:0x80134}
            if variant in ('alias','chain'): coldpts[0x3071]=0x33071
            for linear in coldpts.values(): bp(linear-base,True)
        else:
            assert request('m%x,2'%(base+recv))=='881d'
            assert request('m%x,1'%(base+timer))=='fb'
        bp(recv,True); bp(timer,True)
        if chain:
            for linear in [0x340fa,0x34ace,0xc002a]: bp(linear-base,True)
        if net:
            assert request('m%x,2'%(base+nic))=='8916'
            bp(nic,True)
        if dma:
            assert request('m%x,1'%(base+enable))=='fb'
            assert request('m%x,2'%(base+rx))=='8ed9'
            bp(enable,True);bp(rx,True)
            from concurrent.futures import ThreadPoolExecutor
            import network
            pool=ThreadPoolExecutor(max_workers=1)
            tasks=[]
            times=[6,18]
            port=int((d/'host_port.txt').read_text())
            ready=False
        flash=variant in ('flash','web','final','chain')
        flash_pts=(0x80ad,0xe673,0xe724)
        if variant in ('web','final','chain'):
            flash_pts+=(0x4b86,)
            assert request('mc50000,4')=='436f4231'
            assert request('m%x,3'%(base+0x4b86))=='c45ef2'
        if flash:
            assert mode=='stream' and request('m40000,4')=='436f4231'
            assert request('m%x,2'%(base+0x80ad))=='8bc7' and request('m%x,3'%(base+0xe673))=='c45efc'
            for addr in flash_pts: bp(addr,True)
            times=[5,9,13,18] if variant=='flash' else [5,8,9,11,13,16,18]
        if variant=='final': times=[5,8,9,11,13,15,16,19]
        if chain: times=[5,8,9,11,13,16,18,20]
        ticks=False
        nic_seen=False
        count=0
        start=time.monotonic()
        limit=12
        while True:
            send('c')
            # QMP status is also sampled to drain STOP/RESUME notifications.
            import select
            if dma:
                while not select.select([g],[],[],0.10)[0]:
                    dt=time.monotonic()-start
                    if ready and times and dt>times[0]:
                        n=times.pop(0)
                        tasks.append(pool.submit(network.probe,port,d,n))
                    if dt>24: break
                else: dt=time.monotonic()-start
                if dt>24 and not select.select([g],[],[],0)[0]: break
            elif not select.select([g],[],[],0.30)[0]:
                if time.monotonic()-start < limit:
                    if ticks and time.monotonic()-start>4: break
                    if not ticks: break
                    while not select.select([g],[],[],0.25)[0] and time.monotonic()-start<4: pass
                    if not select.select([g],[],[],0)[0]: break
                else: break
            ret=read()
            if not ret.startswith(('T05','S05')): raise ValueError(ret)
            pc=reg(8)&65535
            if chain and pc==0x2a:
                note('Native bootloader handoff reached stream.rom 0xc000:0x002a')
                bp(0x340fa-base,False)
                hmp('info registers')
            elif cold and pc in coldpts:
                if pc==0xfff3:
                    assert reg(0)&65535==0xff01
                    note('Reset window FF01 -> 8000, SPB+100h')
                    ok('P0=00800000')
                if pc==0x119:
                    assert reg(0)&65535==0x300
                    note('RAM copy destination 0300 -> 3000')
                    ok('P0=00300000')
                if pc==0x134:
                    stk=reg(4)&65535
                    assert request('m%x,4'%stk)=='61010003'
                    note('RAM RETF segment 0300 -> 3000, preserve IP=0161')
                    ok('M%x,2:0030'%(stk+2))
                if pc==0x3071:
                    note('Flash address window SI',hex(reg(6)&65535),'-> 0x4000')
                    ok('P6=00400000')
                pc=coldpts.pop(pc)-base
            elif pc==recv or (chain and pc==0x40fa):
                ptr=reg(5)&65535
                off,n=struct.unpack('<HH',bytes.fromhex(request('m%x,4'%(ptr+6))))
                if off>=len(ee): raise ValueError(('EEPROM address',off))
                if count==0 or off!=prev+1 or n==1 or off%256==0:
                    note('EEPROM offset=%04x remaining=%d'%(off,n))
                prev=off
                # Deliver the byte at the receive boundary, before the normal store.
                bx=reg(3)
                val=ee[off]
                if bx&255!=val:
                    ok('P3='+struct.pack('<I',(bx&0xffffff00)|val).hex())
                count+=1
            elif pc==timer or (chain and pc==0x4ace):
                vector=request('m4c,4')
                note('INT 13h vector (LE)',vector,'-> PC INT 08h; PIC auto-EOI, PIT divisor 1193')
                assert vector[4:]==struct.pack('<H',0x3000 if pc==0x4ace else base>>4).hex()
                ok('M20,4:'+vector)
                for ioport,val in [(0x20,0x13),(0x21,8),(0x21,3),(0x21,0xee if net else 0xfe),(0x43,0x36),(0x40,0xa9),(0x40,4)]:
                    ans=hmp('o /b 0x%x 0x%x'%(ioport,val))
                    if ans.strip(): raise ValueError(ans)
                if variant in ('released','alias') or (chain and pc==0x4ace):
                    note('Deassert button by setting bit 11 at ff7a')
                    hmp('o /b 0xff7b 0x08')
                    hmp('i /h 0xff7a')
                ticks=True
            elif flash and pc==0x80ad:
                # RST1 pages C000..FFFF occupy a 4 MiB flash window in 256-byte units.
                note('Flash window geometry: DI',hex(reg(7)&65535),'-> 0x4000')
                ok('P7=00400000')
            elif flash and pc==0xe673:
                # Directory pointer in guest stack. Preserve the logical page in SI.
                if (reg(6)&65535)==0xc500:
                    addr=(reg(5)-2)&65535
                    assert request('m%x,2'%addr)=='00c5'
                    ok('M%x,2:0040'%addr)
                    note('WEB05 directory C500 translated to 4000')
            elif variant in ('web','final','chain') and pc==0x4b86:
                # Guest version strings read flash bytes via 24-bit far pointers.
                # Mirror the referenced page in a single scratch window.
                addr=(reg(5)-14)&65535
                off,seg=struct.unpack('<HH',bytes.fromhex(request('m%x,4'%addr)))
                at=(seg<<8)+off
                if variant in ('final','chain'):
                    # ROM is executing at CS 1000 instead of C000. Map its relative
                    # page references back to the unmodified RST1 records.
                    if not chain and 0x1000<=seg<0x1f00: at+=0xb00000
                    # UNIFULL.SPB has a transport header. The executable header is at +100h.
                    if seg==0xff00 and off<0x10: at+=0x100
                if 0xc00000<=at<=0xffffff:
                    buf=request('m%x,100'%(at&0xffff00))
                    assert len(buf)==512
                    ok('M80000,100:'+buf)
                    ok('M%x,4:'%addr+struct.pack('<HH',at&255,0x8000).hex())
                note('Version source (seg,off)',hex(seg),hex(off),'source',hex(at),'flash alias',0xc00000<=at<=0xffffff)
            elif flash and pc==0xe724:
                # The unmodified ROM has located a packed resource. Translate the
                # resulting pointer from 256-byte segment units to x86 paragraphs.
                seg=reg(2)&65535
                if 0xc500<=seg<0xc81c:
                    mapped=0x4000+((seg-0xc500)<<4)
                    note('WEB05 data',hex(seg),hex(reg(0)&65535),'->',hex(mapped))
                    ok('P2='+struct.pack('<I',mapped).hex())
            elif dma and pc==enable:
                # PCnet needs an init block to latch ring locations. Copy the actual
                # RX and TX layout, mode and MAC into spare guest RAM and load it.
                init=struct.pack('<H6s8sII',0,mac,b'\0'*8,ring|(2<<29),(ring+32)|(1<<29))
                ok('M72000,18:'+init.hex())
                note('PCnet 16-bit INIT, RX/TX',hex(ring),hex(ring+32),init.hex())
                for csr,val in [(0,4),(1,0x2000),(2,7),(0,1),(0,0x0142)]:
                    hmp('o /h 0x9812 0x%x'%csr)
                    hmp('o /h 0x9810 0x%x'%val)
                hmp('i /h 0x9810')
                ready=True
            elif dma and pc==rx:
                # Convert 256-byte units of the DMA segment to x86 paragraphs.
                seg=reg(1)&65535
                note('RX DMA segment',hex(seg),'->',hex(seg<<4))
                assert 0x300<=seg<0x400
                ok('P1='+struct.pack('<I',seg<<4).hex())
            elif net and pc==nic:
                # Move the NIC I/O window out of the PC DMA controller range.
                note('PCnet I/O base from',hex(reg(2)&65535),'to 0x9800, PIC IRQ4 -> INT 0Ch')
                ok('P2='+struct.pack('<I',0x9800).hex())
                nic_seen=True
            else: raise ValueError(('unexpected guest PC',hex(pc)))
            if chain and pc in (0x40fa,0x4ace): pc=0x30000+pc-base
            bp(pc,False)
            single=request('s')
            if not single.startswith(('T05','S05')): raise ValueError(single)
            if pc==recv or pc==rx or (chain and pc==0x340fa-base) or (flash and pc in flash_pts): bp(pc,True)
            if count%16==0 or pc!=recv: op('query-status')
            if time.monotonic()-start>=(26 if dma else limit): 
                note('time limit in adapter');send('c');break
        g.sendall(b'\x03')
        note('Stopped for handoff',read(),'bytes',count,'timer',ticks)
        if dma:
            pool.shutdown(wait=True)
            for pending in tasks: pending.result()
            bp(rx,False)
            if not ready: bp(enable,False)
        if flash:
            for addr in flash_pts: bp(addr,False)
        bp(recv,False)
        if not ticks: bp(timer,False)
        if cold:
            for linear in coldpts.values(): bp(linear-base,False)
        if net and not nic_seen: bp(nic,False)
        note('After handoff, no more byte emulation. Elapsed',round(time.monotonic()-start,3))
        ok('D')
