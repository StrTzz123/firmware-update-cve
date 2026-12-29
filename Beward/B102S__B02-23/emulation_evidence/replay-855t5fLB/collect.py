"""Summarise observed QEMU, guest and curl results separately from the harness report."""
from pathlib import Path
import json, re, hashlib
o=Path(__file__).resolve().parent
q=(o/'qemu.log').read_text()
log=(o/'console.log').read_bytes()
app=(o/'application.log').read_bytes()
forward={int(g):int(h) for h,g in re.findall(r'hostfwd=tcp:127.0.0.1:(\d+)-192.168.0.99:(\d+)',q)}
data={'sample_sha256':hashlib.sha256(Path('sample.fw').read_bytes()).hexdigest(),
      'harness':json.loads((o/'boot.json').read_text())['outcome'],
      'machine':'virt / cortex-a15 / TCG', 'kernel':'vmlinuz-6.1.0-50-armmp',
      'vendor_kernel_boot_confirmed':False,
      'supplements':['OpenWrt ARM libraries','Debian static BusyBox for helpers','inittab and /usr/run','tmpfs config','PL031 aliases','virtio modules'],
      'firmware_busybox_pid1': b'=== LAB: PID 1 ===\n/bin/busybox\ninit\n' in log.replace(b'\r',b''),
      'app_reported_http':b'webs: Listening for HTTP requests at address 192.168.0.99' in app,
      'guest_ip':'192.168.0.99', 'host_bind':'127.0.0.1','host_forwarding_during_run':forward,
      'probes':[], 'upgrade_tested':False, 'login_attempted':False, 'qemu_powered_down':b'reboot: Power down' in log and 'qemu rc=0' in q}
for port,path,f in [(80,'/','http-80.raw'),(80,'/login.asp','login.raw'),(5555,'/','http-5555.raw'),(2000,'/','http-2000.raw')]:
    raw=(o/f).read_bytes() if (o/f).exists() else b''
    data['probes'].append({'guest_port':port,'method':'GET','path':path,'file':f,'bytes':len(raw),'status':raw.partition(b'\r')[0][:100].decode('latin1')})
data['login_page_http_ok']=data['probes'][1]['status'].startswith('HTTP/1.0 200') and b'<title>WEB SERVICE</title>' in (o/'login.raw').read_bytes()
(o/'run_summary.json').write_text(json.dumps(data,indent=2)+'\n')
