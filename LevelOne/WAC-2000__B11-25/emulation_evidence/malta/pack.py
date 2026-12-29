"""Append a second, minimal newc archive. No files in the vendor archive are replaced."""
import gzip, os, pathlib, stat
P=pathlib.Path
W=P(os.environ["W"])
D=P(__file__).resolve().parent
mods=P.home()/"datasets/kernels/malta_419_modules"
buf=bytearray()
def pad():
    buf.extend(b'\0'*(-len(buf)%4))
def add(name, mode=0, data=b'', major=0, minor=0):
    name=name.encode()+b'\0'
    fields=(len(buf)+1,mode,0,0,1,0,len(data),0,0,major,minor,len(name),0)
    buf.extend(b'070701'+b''.join(b'%08x'%x for x in fields)+name)
    pad()
    buf.extend(data)
    pad()
add('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
add('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
add('b11',stat.S_IFDIR|0o755)
mode=os.environ.get("B11_BOARD","0")
for f in ('pre','observe'):
    add('b11/'+f,stat.S_IFREG|0o755,(D/('observe-v1' if f=='observe' and mode in ('3','4') else f)).read_bytes())
if mode in ('1','2','3','4','5','6'):
    board=bytearray(65536)
    for offset,last in ((4,0x56),(0x28,0x56),(0x2e,0x57)):
        board[offset:offset+6]=bytes([0x52,0x54,0,0x12,0x34,last])
    if mode in ('2','3'):
        board=bytearray(bytes.fromhex('52541612365a') * 10923)[:65536]
        for offset,last in ((4,0x56),(0x22,0x57),(0x28,0x56),(0x2e,0x57),(0x8004,0x57),(0xe000,0x56),(0xe006,0x57)):
            board[offset:offset+6]=bytes([0x52,0x54,0,0x12,0x34,last])
    if mode in ('4','5','6'):
        # Separate MAC addresses for the two virtual NICs, zero-filled remainder.
        board=bytearray(65536)
        for offset,last in ((4,0x57),(0x28,0x57),(0xe000,0x56)):
            board[offset:offset+6]=bytes([0x52,0x54,0,0x12,0x34,last])
        if mode=='6':
            add('b11/no-button',stat.S_IFREG|0o444,b'1')
        else:
            add('b11/reboot-log',stat.S_IFREG|0o755,(D/('reboot-log-v1' if mode=='4' else 'reboot-log')).read_bytes())
    if mode in ('3','4','5','6'): add('b11/early',stat.S_IFREG|0o444,b'1')
    add('b11/factory.bin',stat.S_IFREG|0o444,board)
    add('b11/board-setup',stat.S_IFREG|0o755,(D/'board-setup').read_bytes())
for f in ('mii.ko','pcnet32.ko'):
    add('b11/'+f,stat.S_IFREG|0o644,(mods/f).read_bytes())
add('TRAILER!!!')
buf.extend(b'\0'*(-len(buf)%512))
vendor=(W/'vendor.cpio').read_bytes()
assert len(vendor)%4==0 and b'TRAILER!!!' in vendor[-1024:]
with (W/'boot.cpio.gz').open('wb') as fp:
    fp.write(gzip.compress(vendor+buf,compresslevel=2,mtime=0))
