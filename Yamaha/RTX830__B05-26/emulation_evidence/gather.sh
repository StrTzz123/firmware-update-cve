#!/usr/bin/env bash
set -euo pipefail
cp out/net/console.log out/console.log
cp out/net/kernel.log out/kernel.log
cp out/net/ss-last.stdout out/netstat.txt
cat out/net/curl-{first,last}.stderr > out/probes.txt
tcpdump -nn -tttt -e -r out/net/labnet.pcap >out/net/packets.txt 2>out/net/tcpdump.stderr
python - <<'PY'
from pathlib import Path
import re,json
D=Path('out/net')
b=(D/'kernel.log').read_bytes()
names=re.findall(rb'###([^:\n]+): process id=(0x[0-9a-fA-F]+)',b)
Path('out/tasks.tsv').write_text('OSE task\tPID\n'+''.join(k.decode()+'\t'+v.decode()+'\n' for k,v in names))
lines=bytes(b).replace(b'\0',b'').decode('latin1').splitlines()
Path('out/kernel_readable.txt').write_text('\n'.join(lines)+'\n')
data=dict(arch='ARMv7-A A32 little-endian',system='OSE',machine='xilinx-zynq-a9 + local peripheral models',
          qemu_pid=int((D/'pid.txt').read_text()),qemu_exit=int((D/'qemu.exit').read_text()),
          kernel_up=b'kernel is up.' in b,core_startup_complete=b'Core startup complete.' in b,
          serial_bytes=(D/'console.log').stat().st_size,process_ids_logged=len(names),
          boot_probe_outcome=json.loads(Path('out/boot.json').read_text())['outcome'],
          guest_listeners=None,host_bind='127.0.0.1',host_port=int((D/'host_port.txt').read_text()),
          forward_target='192.168.100.1:80',target_verified=False,
          network='restricted QEMU slirp on Zynq Cadence GEM; Armada SMI/MDIO register simulation only, no MVNETA DMA',
          probes=[])
for label in ('first','last'):
 base=D/('curl-'+label)
 data['probes'].append(dict(label=label,request='GET /',curl_exit=int(base.with_suffix('.exit').read_text()),
    response_bytes=base.with_suffix('.stdout').stat().st_size,stderr=str(base.with_suffix('.stderr'))))
Path('out/run.json').write_text(json.dumps(data,indent=2)+'\n')
PY
