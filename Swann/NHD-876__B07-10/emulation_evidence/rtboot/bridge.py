"""Connect this guest's GMAC descriptor rings to an isolated QEMU user network."""
import time,struct,socket,os,mmap,subprocess as sp
from pathlib import Path
class Net:
    def __init__(self,cmd,dir):
        self.d=dir
        self.log=(dir/'ethernet.log').open('w',buffering=1)
        self.pending=b''
        self.rx=0
        self.curl=[]
        self.port=0
        self.local,self.peer=socket.socketpair()
        self.local.settimeout(.3)
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            self.port=s.getsockname()[1]
        i=cmd.index('-nic')
        cmd[i:i+2]=['-net','user,restrict=on,hostfwd=tcp:127.0.0.1:%d-10.0.2.15:80'%self.port,'-net','socket,fd=%d'%self.peer.fileno()]
        (dir/'forward.txt').write_text('127.0.0.1:%d -> 10.0.2.15:80 (QEMU user, restrict=on)\n'%self.port)
        with open(os.environ['QMEM'],'r+b') as f:self.m=mmap.mmap(f.fileno(),0)
    def get(self,a):return struct.unpack_from('<I',self.m,a)[0]
    def put(self,a,v):struct.pack_into('<I',self.m,a,v)
    def info(self,way,b):
        s='%8.3f %s %d bytes '%(time.monotonic()-self.start,way,len(b))
        if b[12:14]==b'\x08\x06' and len(b)>=42:
            s+='ARP op=%d %s -> %s'%(b[21],socket.inet_ntoa(b[28:32]),socket.inet_ntoa(b[38:42]))
        elif b[12:14]==b'\x08\x00' and len(b)>=38:
            src,dst=struct.unpack_from('!HH',b,34)
            s+='IPv4 protocol=%d %s:%d -> %s:%d'%(b[23],socket.inet_ntoa(b[26:30]),src,socket.inet_ntoa(b[30:34]),dst)
            if b[23]==6 and len(b)>=48:s+=' flags=%02x'%b[47]
            if b[23]==17 and src in (67,68) and len(b)>284 and b[282]==53:s+=' DHCPtype=%d'%b[284]
        else:s+='type='+b[12:14].hex()
        print(s,file=self.log)
    def step(self,start):
        self.start=start
        base=self.get(0xe0601010)
        if not 0xa0000000<=base<=0xa7fff000:return
        for i in range(32):
            d=base+32*i
            status=self.get(d)
            if not status&0x80000000:continue
            n=self.get(d+4)&2047
            buf=self.get(d+8)
            if 14<=n<=1600 and 0xa0000000<=buf<0xa7fff000:
                b=self.m[buf:buf+n]
                self.info('tx',b)
                self.local.sendall(struct.pack('!I',n)+b)
            self.put(d,status&0x7fffffff)
        import select
        if select.select([self.local],[],[],0)[0]:
            data=self.local.recv(65536)
            if not data:raise IOError('net socket closed')
            self.pending+=data
        if len(self.pending)<4:return
        n=int.from_bytes(self.pending[:4],'big')
        if n+4>len(self.pending):return
        irq=self.get(0xe0200030)
        if irq or not self.get(0xe060101c)&64:return
        base=self.get(0xe060100c)
        if not 0xa0000000<=base<=0xa7fff000:return
        d=base+32*self.rx
        buf=self.get(d+8)
        if not (self.get(d)&0x80000000 and 0xa0000000<=buf<=0xa7fff000):return
        assert 14<=n<=1596
        b=self.pending[4:n+4]
        self.pending=self.pending[n+4:]
        self.info('rx',b)
        self.m[buf:buf+n+4]=b+b'\0'*4
        self.put(d,((n+4)<<16)|0x320)
        self.rx=(self.rx+1)%120
        self.put(0xe0601014,0x10040)
        self.put(0xe0200030,irq|32768)
    def probe(self,t):
        tag='curl-%02d'%t
        cmd=['curl','-q','--noproxy','*','-iv','--http1.1','--max-time','3','--connect-timeout','2','-H','Host: 192.168.0.1','-H','Connection: close','http://127.0.0.1:%d/'%self.port]
        import shlex
        (self.d/(tag+'.cmd')).write_text(shlex.join(cmd)+'\n')
        with (self.d/(tag+'.out')).open('wb') as o,(self.d/(tag+'.err')).open('wb') as e:
            self.curl.append((tag,sp.Popen(cmd,stdout=o,stderr=e)))
    def finish(self):
        for tag,proc in self.curl:
            (self.d/(tag+'.exit')).write_text(str(proc.wait(timeout=5))+'\n')
        self.local.close()
        self.log.close()
        self.m.close()

