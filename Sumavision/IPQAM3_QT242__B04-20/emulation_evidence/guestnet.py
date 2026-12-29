"""Read-only QMP snapshot for the supplied VxWorks 5.5.1 image.
Field offsets follow inetstatShow, tcpShowInit, ifShow in this specific ROM."""
import re,struct,socket
def snapshot(monitor,f):
 def w(*a): print(*a,file=f,flush=True)
 def get(addr,n=4):
  if not (0x20181000<=addr<0x22000000-n):raise ValueError(hex(addr))
  data=monitor('xp /%dwx 0x%x'%((n+3)//4,addr))
  raw=b''.join(struct.pack('<I',int(i,16)) for i in re.findall('0x([0-9a-fA-F]{8})',data))
  if len(raw)<n:raise ValueError(data)
  return raw[:n]
 def val(b,off=0):return struct.unpack_from('<I',b,off)[0]
 def word(a):return val(get(a))
 def string(a):return get(a,16).split(b'\0')[0].decode('ascii','replace')
 def table(p):
  seen=set()
  while p and p not in seen and len(seen)<64:
   seen.add(p);yield p;p=word(p)
 def endpoint(b,o):return socket.inet_ntoa(b[o:o+4])+':'+str(int.from_bytes(b[o+4:o+6],'big'))
 w('QMP xp: QT242 guest VxWorks RAM, not Linux ss output')
 w('tickGet counter',word(0x2037cfd8),'load enabled',word(0x20259784),'loaded',word(0x20259788))
 w('Interfaces (ifShow offsets)')
 iface=word(0x2037ae54)
 for _ in range(8):
  if not iface:break
  b=get(iface,32);name=string(val(b))+str(int.from_bytes(b[22:24],'little'))
  w(hex(iface),name,'flags',hex(int.from_bytes(b[26:28],'little')))
  a=val(b,8)
  for j in range(8):
   if not a:break
   record=get(a,48);sa=get(val(record),8)
   if sa[1]==2:w('   IPv4',socket.inet_ntoa(sa[4:8]),'subnet mask',hex(val(record,0x2c)))
   a=val(record,16)
  iface=val(b,4)
 w('PCB proto local foreign state (inetstatShow / tcpShowInit offsets)')
 for proto,ptr in [('TCP',0x2026129c),('UDP',0x20261298)]:
  head=word(ptr)
  if not head:continue
  for pcb in table(word(head)):
   b=get(pcb,44);state='-'
   if proto=='TCP' and val(b,40):
    n=word(val(b,40)+8)&65535
    st=word(0x20262fc4)
    state=string(word(st+4*n)) if st and n<11 else str(n)
   w(hex(pcb),proto,endpoint(b,28),endpoint(b,20),state)
