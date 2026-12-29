"""Cross-check curl against the firmware's emulated transmit descriptors."""
import sys, json, re, hashlib
from pathlib import Path
base=Path(sys.argv[1])
run=base/'lan'
raw=(run/'qtest.log').read_text()
packets=re.findall(r'\[R [^\]]+\] read 0x23f0[0-9a-f]+ 0x[0-9a-f]+\n\[S [^\]]+\] OK 0x([0-9a-fA-F]+)',raw)
frames=[]
for p in packets:
    b=bytes.fromhex(p)
    if len(b)<54 or b[12:14]!=b'\x08\0' or b[23]!=6: continue
    tcp=14+4*(b[14]&15)
    if int.from_bytes(b[tcp:tcp+2],'big')!=80: continue
    payload=b[tcp+4*(b[tcp+12]>>4):14+int.from_bytes(b[16:18],'big')]
    if payload.startswith(b'HTTP/'): frames.append(payload)
port=int((run/'host_port.txt').read_text())
listeners=(run/'ss.txt').read_text()
data={'boot_probe':json.loads((base/'boot.json').read_text())['outcome'],
      'system_emulator':'qemu-system-arm / arm926 / none + peripheral models',
      'load_addr':'0x20000000','reset_target':'0x204bf450','linux_rootfs':False,
      'fully_booted':None, 'guest_ip':'10.0.2.15','guest_port':80,
      'host_bind':'127.0.0.1','host_port':port,'host_listener_observed':f'127.0.0.1:{port}' in listeners,
      'qemu_status':(run/'status.txt').read_text().strip(),'serial_bytes':(run/'console.log').stat().st_size,
      'tx_response_count':len(frames),'probes':[]}
for file in sorted(run.glob('curl*.out')):
    body=file.read_bytes()
    resp=body.split(b'\r\n\r\n',1)
    matched=body in frames
    if matched:
        frames.remove(body)
    data['probes'].append({'probe':'GET /','file':str(file.relative_to(base)), 'exit':int(file.with_suffix('.exit').read_text()),
                          'response_headers':resp[0].decode('latin1').splitlines(),'resp_bytes':len(body),
                          'body_bytes':len(resp[-1]) if len(resp)==2 else 0,'ends_with_NUL':body.endswith(b'\0'),
                          'sha256':hashlib.sha256(body).hexdigest(), 'matches_guest_tx':matched,
                          'homepage':b'<TITLE>MB340 Print Server</TITLE>' in body})
ok=bool(data['probes'] and data['host_listener_observed'] and 'exit=0' in data['qemu_status'] and
        all(p['matches_guest_tx'] and p['homepage'] and not p['exit'] and p['response_headers'][0].startswith('HTTP/1.1 200') for p in data['probes']))
data['outcome']='HTTP root verified' if ok else 'Review logs'
result=json.dumps(data,ensure_ascii=False,indent=2)
(base/'system_boot.json').write_text(result+'\n')
print(result)
sys.exit(0 if ok else 1)
