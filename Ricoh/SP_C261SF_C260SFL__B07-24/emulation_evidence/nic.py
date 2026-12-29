"""Isolated ARM guest GMAC ring adapter to this instance's restricted QEMU user network."""
import socket, time, struct, os, subprocess, shlex
from collections import deque
class LocalNet:
    def __init__(self,d,cold=False):
        self.d=d
        self.log=(d/'nic.log').open('w',buffering=1)
        self.rx=self.tx=0
        self.nr=self.nt=0
        self.queue=deque(maxlen=64)
        self.partial=b''
        self.next_poll=0
        self.host,self.guest=socket.socketpair()
        self.host.setblocking(False)
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            self.port=s.getsockname()[1]
        self.fd=self.guest.fileno()
        # Address is confined to isolated slirp. Never connect to a non-loopback host.
        guest_ip='11.22.33.44' if cold else '10.0.2.15'
        subnet='net=11.22.33.0/24,' if cold else ''
        self.args=['-net',f'user,restrict=on,{subnet}hostfwd=tcp:127.0.0.1:{self.port}-{guest_ip}:80',
                   '-net','socket,fd=%d'%self.fd]
        self.curl=None
        self.page=None
        print(f'slirp TCP 127.0.0.1:{self.port} -> {guest_ip}:80',file=self.log)
    def attach(self,irq):
        self.guest.close()
        self.irq=irq
        self.read=irq.read
        irq.net=self
        self.started=time.monotonic()
    def wr(self,a,v):
        self.irq.call('writel %#x %#x'%(a,v))
    def block(self,a,n):
        if not (0x1000<=a<=0x10000000-n and 0<n<=2048):return b''
        return self.irq.block('read %#x %#x'%(a,n))
    def poll(self,now):
        if now<self.next_poll:return False
        self.next_poll=now+(.003 if self.tx else .08)
        if now-self.started<4:return False
        if not self.tx:
            tx=self.read(0xf0019010)
            rx=self.read(0xf001900c)
            if not (0x1000<tx<0x10000000 and 0x1000<rx<0x10000000):return False
            self.tx0=self.tx=tx
            self.rx0=self.rx=rx
            print('tx=%#x rx=%#x'%(tx,rx),file=self.log)
        try:
            data=self.host.recv(65536)
            self.partial+=data
        except BlockingIOError:pass
        while len(self.partial)>=4:
            size=struct.unpack('>I',self.partial[:4])[0]
            if len(self.partial)<4+size:break
            self.queue.append(self.partial[4:4+size])
            self.partial=self.partial[4+size:]
        status=0
        for i in range(16):
            if not self.read(self.tx)&0x80000000:break
            flags,ctrl,a,b=struct.unpack('<4I',self.block(self.tx,16))
            frame=self.block(a,ctrl&8191)
            if not (14<=len(frame)<=1600):break
            self.host.sendall(struct.pack('>I',len(frame))+frame)
            self.nt+=1
            if self.nt<=150:print('TX',self.nt,hex(self.tx),hex(flags),hex(ctrl),len(frame),frame[:42].hex(),file=self.log)
            self.wr(self.tx,flags&0x7fffffff)
            self.tx=self.tx0 if flags&0x200000 else self.tx+24
            status|=1
        while self.queue:
            flags,ctrl,a,b=struct.unpack('<4I',self.block(self.rx,16))
            if not (flags&0x80000000 and 0x1000<a<0xffff800):break
            data=self.queue.popleft()
            if len(data)>min(1600,ctrl&8191):continue
            data=data.ljust(60,b'\0')+b'\0'*4
            self.irq.call('write %#x %#x 0x%s'%(a,len(data),data.hex()))
            self.wr(self.rx,(len(data)<<16)|0x300)
            self.nr+=1
            if self.nr<=150:print('RX',self.nr,hex(self.rx),len(data),data[:42].hex(),file=self.log)
            self.rx=self.rx0 if ctrl&0x8000 else self.rx+24
            status|=0x40
        if status:
            self.wr(0xf0019014,self.read(0xf0019014)|0x10000|status)
        pending=self.read(0xf0019014)&self.read(0xf001901c)&0x41
        if pending and self.read(0xf0005084)&0x10:
            self.wr(0xf0005064,self.read(0xf0005064)|0x10)
            return True
        return False
    def probe(self,pid):
        if self.curl is not None:return
        argv=['curl','-q','--noproxy','*','--raw','-i','-v','-sS','--connect-timeout','3','--max-time','8','http://127.0.0.1:%d/'%self.port]
        (self.d/'curl.cmd').write_text(shlex.join(argv)+'\n')
        if f'pid={pid},'.encode() not in self.sockets():
            raise RuntimeError('forward not bound by this QEMU')
        self.curl=subprocess.Popen(argv,stdout=(self.d/'http.raw').open('wb'),stderr=(self.d/'probes.txt').open('wb'))
    def follow_home(self,pid):
        if not self.curl or self.curl.poll()!=0 or self.page:return
        if b'url=index.asp' not in (self.d/'http.raw').read_bytes().lower():return
        if f'pid={pid},'.encode() not in self.sockets():return
        args=list(self.curl.args)
        args[-1]+='index.asp'
        (self.d/'index.cmd').write_text(shlex.join(args)+'\n')
        self.page=subprocess.Popen(args,stdout=(self.d/'index.raw').open('wb'),stderr=(self.d/'index.verbose').open('wb'))
    def sockets(self):
        return subprocess.check_output(['ss','-lntp','sport','=',str(self.port)])
    def finish(self):
        if self.curl is not None:
            (self.d/'curl.exit').write_text(str(self.curl.wait(timeout=10))+'\n')
        if self.page:
            (self.d/'index.exit').write_text(str(self.page.wait(timeout=10))+'\n')
        print('tx_frames=%d rx_frames=%d'%(self.nt,self.nr),file=self.log)
        (self.d/'ss-forward.txt').write_bytes(self.sockets())
        self.host.close()
