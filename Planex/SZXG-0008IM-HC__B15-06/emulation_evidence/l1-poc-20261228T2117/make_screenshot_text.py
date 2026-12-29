import json, os, re
R = os.path.abspath('.')
def clean(l):
    l = l.rstrip('\r\n').replace('\x1b[H\x1b[J', '').replace('\x1b', '')
    return re.sub(r'^\[\s*\d+\.\d+\] ', '', l)
KEEP = re.compile(r'^(~ # )?(--- flash: the /dev/mtdchar|mtdchar6 |--- upgrade case:|\[lab\]|\[result\]|\[net\]|        /tmp/|        downloaded image|=== B15-06 PoC|Segmentation fault)')
# ---- shot 4: PoC transcript of the final VM run
keep = [l for l in map(clean, open('_work/run_final/console.log', errors='replace').read().split('\n'))
        if l.strip() and 'SHM] shm open fail' not in l and 'invalid module format' not in l and KEEP.search(l)]
start = [i for i, l in enumerate(keep) if 'PoC begin' in l][0]
end = [i for i, l in enumerate(keep) if l.startswith('--- upgrade case: orig.bix')][0]
run = open('_work/run_final/run.txt').read().split('\n')[0]
cmd = re.sub(r' -nic .*', ' -nic user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:<port>-10.0.2.15:80,tftp=<dir> ...', run.split('  ', 1)[1])
cmd = cmd.replace('/home/tangzhizhuo/datasets/kernels/mipseb/', '<kernels>/').replace('/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Planex/SZXG-0008IM-HC__B15-06/_work/', '_work/')
seg = [cmd]
for sep in (' -kernel', ' -append', ' -nic'):            # wrap the long QEMU command line for the screenshot
    a, b = seg[-1].split(sep, 1); seg[-1] = a; seg.append(sep.strip() + ' ' + b)
t4 = ['$ poc/emu/run_l1.py _work out/'] + ['; ' + x for x in seg] + [
      '; serial console of that VM (out/console.log), verbatim except removed repeated vendor "[SHM] shm open fail error=Invalid argument"',
      '; lines and kernel module warnings. TFTP server = QEMU slirp (10.0.2.2). Each case runs the vendor job',
      "; 'handler -f web_tftp_action dl_fw' with request 'tftp %10.0.2.2 %<file> %0 %WEB %192.168.1.66'.",
      "; '[lab] vendor updater executed:' lines are printed by a logging wrapper installed as /usr/bin/tftp in the guest; it then",
      "; execs the firmware's own busybox tftp. '~ #' is the firmware's unauthenticated serial shell prompt."] + keep[start:end]
open('_work/shot4.txt', 'w').write('\n'.join(t4) + '\n')
open('_work/shot4.txt', 'w').write('\n'.join(t4) + '\n')
first = [i for i, l in enumerate(t4, 1) if l.startswith('--- upgrade case: evil.bix')][0]
s = list(range(first, first + 8))                       # the forged-image case, up to its write status
json.dump({"output": os.path.join(R, 'image', '4_emulation.png'), "lang": "text", "start_line": 1, "hl_lines": s,
           "title": "QEMU full-system (qemu-system-mips Malta, vendor userland): vendor upgrade job accepts forged evil.bix - real console log",
           "code": open('_work/shot4.txt').read()}, open('_work/shot4.json', 'w'))
for i, l in enumerate(t4, 1): print('%2d %s' % (i, l[:150]))
print('hl', s)
# ---- shot 5
c = open('_work/run_web/console.log', errors='replace').read().split('\n')
want = ('=== B15-06 lab init', 'eth0: link up', '=== exec firmware /init', 'Mount PROC File System', 'Mount Main SQFS File System',
        'Init OEM_INFOR', '=== B15-06 observer', 'LISTEN', '=== B15-06 PoC begin')
t5 = []
for l in c:
    l = clean(l)
    if any(w in l for w in want): t5.append(l)
    if 'PoC begin' in l: break
t5.append('; out/run.txt')
for l in open('_work/run_web/run.txt').read().split('\n')[1:]:
    if l.strip(): t5.append(l.split('  ', 1)[-1] if False else l.replace('/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Planex/SZXG-0008IM-HC__B15-06/_work/', '_work/'))
for f in ('http_index.txt', 'http_login.txt'):
    d = open('_work/run_web/' + f, 'rb').read()
    head, _, b = d.partition(b'\r\n\r\n')
    t5.append('; out/%s (%d bytes): response headers + start of body' % (f, len(d)))
    t5 += [x.decode('latin1') for x in head.split(b'\r\n')[:4]]
    t5.append('    ' + b[:110].decode('latin1').replace('\n', ' ').replace('\r', ''))
open('_work/shot5.txt', 'w').write('\n'.join(t5) + '\n')
for i, l in enumerate(t5, 1): print('%2d %s' % (i, l[:175]))
hl5 = [i for i, l in enumerate(t5, 1) if 'HTTP/1.1 200 OK' in l or 'Server: Hydra' in l or 'LISTEN' in l or 'exec firmware /init' in l]
json.dump({"output": os.path.join(R, 'image', '5_emulation.png'), "lang": "text", "start_line": 1, "hl_lines": hl5,
           "title": "QEMU full-system: firmware /init + /etc/rc run; vendor Boa serves the firmware's own pages (real console + HTTP responses)",
           "code": open('_work/shot5.txt').read()}, open('_work/shot5.json', 'w'))
