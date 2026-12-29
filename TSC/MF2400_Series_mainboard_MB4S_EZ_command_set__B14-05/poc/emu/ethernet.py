"""Minimal EMAC descriptor bridge to the QEMU user network via a private stream."""
import socket, struct, time, subprocess, shlex, select, os, sys
PLAN=[tuple(x.split(':')) for x in os.environ.get('B14_PLAN','').split(',') if x]
PLDIR=os.environ.get('B14_PL','.')


MAC=0xf802c000
def local_port():
    with socket.socket() as temp:
        temp.bind(('127.0.0.1',0))
        return temp.getsockname()[1]

class Emac:
    def __init__(self,folder,port,qt,read,write):
        self.folder=folder
        self.port=port
        self.qt,self.read,self.write=qt,read,write
        self.log=open(folder/'ethernet.log','w',buffering=1)
        self.sk=socket.socket(socket.AF_UNIX)
        self.sk.settimeout(1)
        self.sk.connect('_work/'+folder.name+'.net')
        self.rx=b''
        self.index=0
        self.txindex=0
        self.attempts=[]
        self.senders=[]
        self.sent=set()
        self.activity=False
        self.prev=0
        self.epoch=time.monotonic()
    def dump(self,way,data):
        typ=data[12:14]
        info=typ.hex()
        if typ==b'\x08\x06':
            info='ARP op %s %s -> %s' % (int.from_bytes(data[20:22],'big'),socket.inet_ntoa(data[28:32]),socket.inet_ntoa(data[38:42]))
        if typ==b'\x08\x00' and len(data)>=42:
            proto={6:'TCP',17:'UDP',1:'ICMP'}.get(data[23],str(data[23]))
            sport,dport=struct.unpack_from('!HH',data,34)
            info=f'{proto} {socket.inet_ntoa(data[26:30])}:{sport} -> {socket.inet_ntoa(data[30:34])}:{dport}'
            if proto=='TCP' and len(data)>=54: info+=f' flags={data[47]:02x}'
            if proto=='UDP' and len(data)>284 and sport in (67,68): info+=f' DHCP type={data[284]} yiaddr={socket.inet_ntoa(data[58:62])}'
        print('%.3f'% (time.monotonic()-self.epoch),way,len(data),info,file=self.log)
    def transmit(self):
        base=self.read(MAC+0x1c)
        if base!=0x23f07c00: return False
        sent=False
        for _ in range(2):
            desc=base+self.txindex*8
            status=self.read(desc+4)
            if status&0x80000000 or not status&0x8000: break
            addr=self.read(desc)
            size=status&0x7ff
            if not (14<=size<=1536 and 0x23f09c10<=addr and addr+size<=0x23f0a810):
                raise ValueError(f'Unexpected TX descriptor {addr:x} {status:x}')
            data=bytes.fromhex(self.qt(f'read {addr:#x} {size:#x}')[2:])
            assert len(data)==size
            self.dump('TX',data)
            self.sk.sendall(struct.pack('!I',size)+data)
            self.write(desc+4,status|0x80000000)
            self.txindex=(self.txindex+1)%2
            sent=True
        if sent:
            self.write(MAC,self.read(MAC)&~0x200)
        return sent
    def receive(self):
        try:
            if select.select([self.sk],[],[],0)[0]:
                data=self.sk.recv(8192)
                if not data: raise ConnectionError('stream closed')
                self.rx+=data
        except BlockingIOError: pass
        if len(self.rx)<4: return False
        size=struct.unpack('!I',self.rx[:4])[0]
        if not (14<=size<=1536): raise ValueError(f'frame size {size}')
        if len(self.rx)<size+4: return False
        frame=self.rx[4:size+4].ljust(60,b'\0')
        base=self.read(MAC+0x18)
        if base!=0x23f07c10: return False
        chunks=[]
        for start in range(0,len(frame),128):
            index=(self.index+start//128)%1024
            desc=base+index*8
            item=self.read(desc)
            if item&1: return False
            addr=item&~3
            if addr!=0x23f0a810+index*128:
                raise ValueError(f'Unexpected RX descriptor {index}, {addr:x}')
            status=(0x4000 if start==0 else 0)
            if start+128>=len(frame):
                status|=0x8000|len(frame)|(0x80000000 if frame[:6]==b'\xff'*6 else 0x04000000)
            chunks.append((desc,item,addr,status,frame[start:start+128]))
        self.rx=self.rx[size+4:]
        for desc,item,addr,status,piece in chunks:
            self.qt(f'write {addr:#x} {len(piece):#x} 0x{piece.hex()}')
            self.write(desc+4,status)
            self.write(desc,item|1)
        self.index=(self.index+len(chunks))%1024
        self.dump('RX',frame)
        return True
    def service(self,i,pit):
        # IRQ is asserted once per event. Select the current vector before the vector load.
        if self.prev:
            for off in (0x24,0x14,0x20): self.write(MAC+off,0)
            self.write(0xfffff100,pit)
            self.prev=0
        if not self.activity and self.read(MAC+0x18)==0x23f07c10:
            self.activity=True
            print('RX descriptors initialized',i,file=self.log)
        if self.activity:
            tx=self.transmit()
            rx=self.receive()
            if tx or rx:
                vector=self.read(0xfffff0e0)
                assert vector==0x20322ca4
                self.prev=(0x80 if tx else 0)|(2 if rx else 0)
                self.write(MAC+0x24,self.prev)
                self.write(MAC+0x14,0x20 if tx else 0)
                self.write(MAC+0x20,2 if rx else 0)
                self.write(0xfffff100,vector)
        if i in (300,1300) and (not self.attempts or self.attempts[-1].poll() is not None):
            self.launch_curl()
        for tick,mode,arg in PLAN:
            if i!=int(tick) or (tick,mode,arg) in self.sent: continue
            self.sent.add((tick,mode,arg))
            print('tick',i,'PLAN',tick,mode,arg,file=self.log)
            if mode=='curl':
                self.launch_curl()
            else:
                gport=9100 if mode=='raw' else 515
                stem='send_%s_%s'%(mode,tick)
                ports=dict(kv.split('=') for kv in os.environ.get('B14_PORTS','').split(',') if kv)
                cmd=[sys.executable,'-I','send_file.py',mode,str(ports.get(str(gport))),str(gport),os.path.join(PLDIR,arg),str(self.folder/(stem+'.log'))]
                (self.folder/(stem+'.cmd')).write_text(shlex.join(cmd)+'\n')
                self.senders.append(subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=open(self.folder/(stem+'.err'),'wb')))
    def launch_curl(self):
            label=f'curl{len(self.attempts)+1}'
            cmd=['curl','-q','--noproxy','*','--http1.1','--raw','-i','-v','--connect-timeout','2','--max-time','4','-H','Connection: close',f'http://127.0.0.1:{self.port}/']
            (self.folder/(label+'.cmd')).write_text(shlex.join(cmd)+'\n')
            with open(self.folder/(label+'.out'),'wb') as out,open(self.folder/(label+'.err'),'wb') as err:
                self.attempts.append(subprocess.Popen(cmd,stdout=out,stderr=err))
    def close(self):
        self.sk.close()
        for p in self.senders:
            try: p.wait(timeout=12)
            except subprocess.TimeoutExpired:
                p.kill(); p.wait()
        for k,p in enumerate(self.attempts,1):
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            (self.folder/f'curl{k}.exit').write_text(str(p.returncode)+'\n')
        self.log.close()
