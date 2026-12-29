#!/usr/bin/env python3
"""Host-side (static / qemu-user) evidence for the PoC images; no device is touched.
Everything is collected in memory and written once (multi-writer appends on CephFS proved unreliable).
Usage: host_evidence.py <_work> <evidence_out_dir>"""
import os, pathlib, subprocess, sys, time
W = pathlib.Path(sys.argv[1]); EV = pathlib.Path(sys.argv[2]); EV.mkdir(parents=True, exist_ok=True)
FW = '/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_15/snr/NWS-SNR-AP622-I-1.2.6-2612021341-e0c4572b.bin'
env = dict(os.environ, PATH=os.path.expanduser('~/.conda/envs/iotverify/bin:') + os.environ['PATH'])
out = ['# Host-side evidence, %s, host %s' % (time.strftime('%Y-%m-%d %H:%M:%S %z'), os.uname().machine)]
def run(cmd, cwd=None):
    r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True, errors='replace')
    out.append('$ ' + cmd)
    out.append(r.stdout.rstrip('\n'))
    if r.stderr.strip():
        out.append('[stderr] ' + r.stderr.strip()[:400])
    out.append('  rc=%d' % r.returncode)
    out.append('')
q = 'qemu-aarch64 -L %s %s' % (W / 'rootfs', W / 'rootfs/usr/bin/fwtool')
craft = W / 'craft'
out.append('## PoC image artifacts (built by poc/craft.sh)')
run('sha256sum ' + FW, cwd=craft)
run('tar -tvf evil.bin      # CONTROL and kernel members are the vendor originals; root is the backdoored SquashFS', cwd=craft)
run('sha256sum evil.bin ctrl_otherboard.bin root_evil %s' % (W / 'unpack/sysupgrade-snr-ap622-i/root'), cwd=craft)
run('unsquashfs -ll root_evil 2>/dev/null | grep -E "poc_backdoor|openwrt_release"', cwd=craft)
run('unsquashfs -cat root_evil etc/init.d/poc_backdoor 2>/dev/null     # payload implanted in the rootfs', cwd=craft)
run('unsquashfs -cat root_evil etc/openwrt_release 2>/dev/null | head -2', cwd=craft)
out.append('## Vendor fwtool (AArch64, taken from the firmware) under qemu-aarch64 user mode (Level 2)')
run('%s --version | head -1' % 'qemu-aarch64')
run('%s -q -i /dev/stdout %s      # original image' % (q, FW), cwd=craft)
run('%s -q -i /dev/stdout evil.bin      # attacker image with re-stamped trailer: accepted' % q, cwd=craft)
run('%s -q -i /dev/stdout ctrl_otherboard.bin' % q, cwd=craft)
run('%s -i /dev/stdout %s      # same metadata with one byte changed and the trailer NOT re-stamped (no -q, error text shown)' % (q.replace(' -q ', ' '), W / 't_mod_nocrc.bin'), cwd=craft)
out.append('## fwtool metadata block / trailer of the original image (python struct)')
import struct
fw = open(FW, 'rb').read()
length = struct.unpack('>I', fw[-4:])[0]
out += ['file size            %d' % len(fw), 'tar archive ends at  %d' % 15483392,
        'fwtool metadata      offset %d, length %d (23 NUL bytes + JSON text + LF)' % (len(fw) - 16 - length, length),
        'trailer (16 bytes)   offset %d: magic %r crc32(le) %08x version(le) %d length(be) %d' % (
            len(fw) - 16, fw[-16:-12], struct.unpack('<I', fw[-12:-8])[0], struct.unpack('<I', fw[-8:-4])[0], length), '']
out.append('## FIT structure of the kernel member (poc/fit_parse.py): hash nodes only, no signature node')
run('python3 -I %s %s | grep -E "algo|signature|rootfs|kernel =|fdt ="' % (pathlib.Path(__file__).resolve().parent / 'fit_parse.py', W / 'unpack/sysupgrade-snr-ap622-i/kernel'))
text = '\n'.join(out) + '\n'
p = EV / 'host_artifacts.txt'
for _ in range(5):
    p.write_text(text)
    if p.read_text() == text:
        break
    time.sleep(0.5)
print('wrote', p, len(text.splitlines()), 'lines', 'verified' if p.read_text() == text else 'MISMATCH')
