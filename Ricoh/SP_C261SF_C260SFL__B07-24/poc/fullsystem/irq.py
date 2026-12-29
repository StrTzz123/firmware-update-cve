"""QTest bridge for two IRQ sources on the single ARM CPU, no external sockets."""
import socket,time
class IRQ:
    def __init__(self,path,d):
        self.s=socket.socket(socket.AF_UNIX)
        self.s.settimeout(1)
        self.s.connect(str(path))
        self.f=self.s.makefile('rb')
        self.out=(d/'irq.log').open('w',buffering=1)
        self.old=d.name.startswith('07')
        self.net=None
        self.tick=0
        self.pulses=0
        self.line='set_irq_in /machine/unattached/device[0] unnamed-gpio-in 0 '
        self.call(self.line+'0')
    def call(self,cmd):
        self.s.sendall((cmd+'\n').encode())
        r=self.f.readline().strip()
        if not r.startswith(b'OK'):raise RuntimeError((cmd,r))
        return int(r.split()[1],0) if len(r.split())>1 else 0
    def block(self,cmd):
        self.s.sendall((cmd+'\n').encode())
        r=self.f.readline().strip()
        if not r.startswith(b'OK 0x'):raise RuntimeError((cmd,r[:64]))
        return bytes.fromhex(r[5:].decode())
    def read(self,a):
        return self.call('readl '+hex(a))
    def until(self,deadline):
        while time.monotonic()<deadline:
            now=time.monotonic()
            dma=self.read(0xf000505c)&0x400
            timer=self.read(0xf000504c)&1
            if now>=self.tick and (self.read(0xf000506c)&1) and (self.read(0xf0004034)&2):
                self.tick=now+(0.005 if self.old else (0.0009 if self.net else 0.0019))
                self.call('writel 0xf000504c 1')
                timer=1
            nic=self.net and self.net.poll(now)
            if nic or timer or (dma and self.read(0xf000507c)&0x400):
                self.call(self.line+'1')
                self.call(self.line+'0')
                self.pulses+=1
                print(f'{now:.6f} pulse={self.pulses} timer={timer} flash={int(bool(dma))}',file=self.out)
            time.sleep(.0003 if self.net else .0005)
    def close(self):
        self.f.close()
        self.s.close()
        self.out.close()
