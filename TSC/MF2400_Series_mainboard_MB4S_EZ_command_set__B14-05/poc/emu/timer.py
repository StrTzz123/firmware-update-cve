"""Deliver periodic, single IRQs into QEMU over two private UNIX sockets.

The monitor stops on the *CPU* IRQ vector to lower the line before the CPU
re-enables nested interrupts. QTest writes peripheral registers and the EMAC receive and transmit rings.
"""
import socket, time


def run(folder, qt, qom, rpc, hmp, regs, count=320, port=None):
    def read(addr):
        return int(qt(f'readl {addr:#x}'),16)
    def write(addr,val):
        qt(f'writel {addr:#x} {val:#x}')
    def irq(level):
        qt(f'set_irq_in {qom} unnamed-gpio-in 0 {level}')
    # Use the firmware-configured SYS vector and PIT state.
    for i in range(12):
        vec=read(0xfffff084)
        if vec==0x20324ab4 and (read(0xfffffe30)>>24)&3 == 3 and read(0x18)==0xe59ff014 and '20509b' in hmp('info registers'):
            break
        rpc('cont')
        time.sleep(0.1)
        rpc('stop')
    else:
        raise RuntimeError('PIT or scheduler has not started')
    write(0xfffff100,vec)
    write(0xfffffe34,1)
    write(0xfffffe38,1<<20)
    sock=socket.socket(socket.AF_UNIX)
    sock.settimeout(0.75)
    sock.connect('_work/'+folder.name+'.irq')
    trace=open(folder/'irq.log','w',buffering=1)
    def send(body):
        data=body.encode()
        sock.sendall(b'$'+data+b'#'+('%02x'%(sum(data)&255)).encode())
        if sock.recv(1)!=b'+': raise RuntimeError('QEMU stub did not ack '+body)
    def get():
        if sock.recv(1)!=b'$': raise RuntimeError('no stop reply')
        data=b''
        while True:
            ch=sock.recv(1)
            if ch==b'#': break
            if not ch: raise RuntimeError('unexpected EOF')
            data+=ch
        suffix=sock.recv(2)
        if len(suffix)==1:
            suffix+=sock.recv(1)
        assert suffix==('%02x'%(sum(data)&255)).encode()
        sock.sendall(b'+')
        return data.decode()
    send('?')
    print('initial:',get(),file=trace)
    send('Z1,18,4')
    assert get()=='OK'
    print('hardware break at 0x18, PIT handler',hex(vec),file=trace)
    device=None
    if port:
        from ethernet import Emac
        device=Emac(folder,port,qt,read,write)
    model=port or folder.name in ('phy','queue')
    def bp(pc,enable):
        send(('Z' if enable else 'z')+f'1,{pc:x},4')
        assert get()=='OK'
    def step_over(pc):
        bp(pc,False)
        send('s')
        assert get().startswith(('T05','S05'))
        bp(pc,True)
    if model:
        bp(0x20322978,True)
        bp(0x203229c0,True)
        # Minimal Clause 22 register model. Synthetic PHY 0 only, no packet backend.
        phy={0:0x1000,1:0x782d,2:0x0181,3:0xb8a0,4:0x01e1,5:0x41e1}
    send('c')
    try:
        for i in range(count):
            time.sleep(0.010 if folder.name in ("ticks","pitirq") else 0.005)
            irq(1)
            try:
                response=get()
            except socket.timeout:
                print('timeout waiting for vector',i+1,file=trace)
                break
            finally:
                irq(0)
            if not response.startswith(('T05','S05')):
                print('unexpected stop',response,file=trace)
                break
            if model:
                send('g')
                pc=int.from_bytes(bytes.fromhex(get()[120:128]),'little')
                if pc in (0x20322978,0x203229c0):
                    frame=read(0xf802c034)
                    dev=(frame>>23)&31
                    reg=(frame>>18)&31
                    if pc==0x20322978:
                        data=phy.get(reg,0) if dev==0 else 0xffff
                        write(0xf802c034,(frame&0xffff0000)|data)
                    else:
                        data=frame&0xffff
                        if dev==0:
                            phy[reg]=0x1000 if reg==0 and data&0x8000 else data
                    print('MDIO',i+1,hex(pc),hex(frame),dev,reg,hex(data),file=trace)
                    step_over(pc)
                    send('c')
                    continue
                assert pc==0x18, hex(pc)
            print(i+1, response, 'ticks=',read(0x21d00618), 'tx=',hex(read(0xfffff21c)),file=trace)
            if folder.name not in ('ticks','pitirq'):
                status=read(0x600008)
                if status & 1:
                    print('HCR self-clear', i+1, hex(status),file=trace)
                    write(0x600008,status&~1)
            if folder.name not in ('ticks','pitirq','ohci'):
                if read(0xf802c008) & 4 == 0:
                    write(0xf802c008,4)
            if device: device.service(i,vec)
            if i<4 or (i+1)%50==0:
                regs.write('---- IRQ #%d at vector ----\n%s\n' % (i+1,hmp('info registers')))
            if folder.name!='ticks':
                send('z1,18,4')
                assert get()=='OK'
                send('s')
                assert get().startswith(('T05','S05'))
                send('Z1,18,4')
                assert get()=='OK'
            send('c')
        time.sleep(0.05)
    finally:
        rpc('stop')
        snap=hmp('info registers')
        print(snap[:300],flush=True)
        regs.write('---- after PIT ----\n%s\n' % snap)
        (folder/'timer_end.txt').write_text(hmp('xp /4wx 0x21d00618')+hmp('xp /4wx 0xfffffe30')+hmp('xp /8wx 0xfffff200'))
        if device: device.close()
        trace.close()
        sock.close()
