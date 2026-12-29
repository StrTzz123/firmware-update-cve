#!/usr/bin/env python3
"""Copy the raw run logs into poc/emu/evidence, build honest excerpts (real lines, omissions marked)
and render the two emulation screenshots.  Usage: shots_emu.py <_work> <report_dir> <run_dir>"""
import json, pathlib, subprocess, sys
W = pathlib.Path(sys.argv[1]); RD = pathlib.Path(sys.argv[2]); RUN = pathlib.Path(sys.argv[3])
EV = RD / 'poc/emu/evidence'; EV.mkdir(parents=True, exist_ok=True)
SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'

def rd(p):
    return (RUN / p).read_bytes().decode('latin1').replace('\r', '')
def wr(p, text):
    p.write_text(text)
    assert p.read_text() == text, 'write mismatch ' + str(p)
def clean(lines):
    return [l.rstrip() for l in lines]
def span(lines, a, b):
    """lines from the first line starting with a up to (excluding) the next line starting with b"""
    i = next(n for n, l in enumerate(lines) if l.startswith(a))
    j = next((n for n, l in enumerate(lines) if n > i and l.startswith(b)), len(lines))
    while j > i and lines[j - 1] == '':
        j -= 1
    return lines[i:j]
def drop_marked(lines, marker):
    """replace runs of lines containing marker by one '[...]' note (if any)"""
    out, note = [], False
    for l in lines:
        if marker in l:
            note = True
            continue
        if note:
            out.append('[... lines with "%s" omitted ...]' % marker); note = False
        out.append(l)
    return out

start = rd('timing.txt').split('\n')[0].strip()
raw = {'guest.log': 'guest_ttyAMA1.log', 'console.log': 'console_ttyAMA0.log', 'ssh.txt': 'ssh.txt', 'ssh_cmd.txt': 'ssh_cmd.txt',
       'attacker_https.log': 'attacker_https.log', 'qemu.cmd': 'qemu.cmd', 'timing.txt': 'timing.txt', 'ssh_port.txt': 'ssh_port.txt'}
wr(EV / 'README_evidence.txt',
   'Raw captures of the full-system QEMU run used in the report (run started %s).\n'
   'Guest: qemu-system-aarch64 -M virt, Debian 6.1.0-50-arm64 kernel, unmodified vendor rootfs as initramfs.\n\n'
   'guest_ttyAMA1.log     guest serial port 2: output of the PoC driver poc/emu/poc.sh (sections A-E)\n'
   'console_ttyAMA0.log   guest serial port 1 (/dev/console): kernel log and the vendor upgrader stage-2 output\n'
   'ssh.txt, ssh_cmd.txt  host side: SSH login over the forwarded port with the factory password (SSH_ASKPASS prints "Admin")\n'
   'attacker_https.log    host side (same network namespace): fake update server, self-signed CN=data.nag.ru, port 8443\n'
   'qemu.cmd, timing.txt, ssh_port.txt  exact QEMU command line and run timing\n'
   'transcript_1.txt, transcript_2.txt  excerpts used for image/4_emulation.png and image/5_emulation.png\n'
   'host_artifacts.txt    host-side (static / qemu-user) evidence for the PoC images\n' % start)
for name, dst in raw.items():
    if (RUN / name).exists():
        wr(EV / dst, rd(name))

guest = clean(rd('guest.log').split('\n')); console = clean(rd('console.log').split('\n'))
ssh = clean([l for l in rd('ssh.txt').split('\n') if l.strip()]); https = rd('attacker_https.log').strip().split('\n')
ssh_port = rd('ssh_port.txt').strip()

# --- transcript 1: default account state, image checks, SSH login
t1 = ['[guest ttyAMA1] run %s' % start]
t1 += span(guest, '### A.', '### B.')
t1 += ['[... banner "### B" and the md5sum/fwtool lines of the three test images omitted (see guest_ttyAMA1.log) ...]']
t1 += span(guest, '$ sysupgrade -T /lab/orig.bin', '[lab] ssh window open')
t1 += ['[host, same network namespace] poc/emu/evidence/ssh.txt  (command line wrapped here; SSH_ASKPASS supplies the password "Admin")',
       '$ ssh -F /dev/null -p %s -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no \\' % ssh_port,
       '      -o PreferredAuthentications=password,keyboard-interactive -o ConnectTimeout=15 -o LogLevel=ERROR Admin@127.0.0.1 \\',
       "      'id; echo LOGIN_SHELL=$0; head -3 /etc/openwrt_release; grep ^Admin /etc/passwd'   (SSH_ASKPASS_REQUIRE=force)"]
t1 += ssh[1:]
text1 = '\n'.join(t1) + '\n'

# --- transcript 2: download channel, vendor CLI upgrade, upgrader output, attacker server log
t2 = ['[guest ttyAMA1] run %s' % start]
sec = span(guest, '### C.', '### D.')
t2 += drop_marked([l for l in sec if not (l.startswith('More details') or l.startswith('curl failed') or l.startswith('establish') or l.startswith('how to fix'))], 'curl help')
t2 = [l for l in t2 if not l.startswith('[... lines with "curl help"')]
t2 += ['[... curl help-text lines omitted ...]']
t2 += span(guest, '### D.', 'Downloading...')
prog = guest[guest.index('Downloading...') + 1]
assert prog.startswith('#=#=#'), prog
t2 += ['Downloading...', '[... curl progress-bar line omitted ...]']
t2 += span(guest, 'Check firmware...', 'Store firmware...')
pipe = guest[guest.index('Store firmware...') + 1]
t2 += ['Store firmware...', '[... pipe_progress output line "." omitted ...]' if pipe == '.' else pipe]
t2 += span(guest, 'Install firmware...', '[lab]')
t2 += ['', '[guest console ttyAMA0 (/dev/console), written by the vendor upgrader in the same run] console_ttyAMA0.log']
c = span(console, 'Sending TERM', '[')
c = drop_marked(c, 'grep: /proc/mtd')
c = drop_marked(c, 'Cannot access MTD device')
t2 += c
t2 += [l for l in console if 'reboot: Restarting system' in l]
t2 += ['', '[host, fake update server in the same network namespace] poc/emu/evidence/attacker_https.log'] + https
text2 = '\n'.join(t2) + '\n'
wr(EV / 'transcript_1.txt', text1); wr(EV / 'transcript_2.txt', text2)

def hl(lines, preds):
    out = [n for n, l in enumerate(lines, 1) if any(p(l) for p in preds)]
    return out
def after(lines, prefix, k=1):
    return [n + 1 + k for n, l in enumerate(lines) if l.startswith(prefix)]
l1 = text1.split('\n')[:-1]
h1 = hl(l1, [lambda l: l.startswith('Admin:$1$'), lambda l: l.startswith('uid=0(Admin)'), lambda l: l == 'ssh_exit=0',
             lambda l: '--force given - will update anyway!' in l]) + [l1.index('Device snr-ap622-i not supported by this image') + 1] + after(l1, '$ sysupgrade -T /lab/evil.bin') + after(l1, '$ sysupgrade -T /lab/ctrl_otherboard.bin')
l2 = text2.split('\n')[:-1]
h2 = (hl(l2, [lambda l: l == 'Version: 9.9.9', lambda l: l == 'Install firmware...', lambda l: l.startswith('ubiupdatevol: error!'),
              lambda l: '"GET /evil.bin' in l, lambda l: 'reboot: Restarting system' in l])
      + after(l2, '$ curl --connect-timeout') + after(l2, '$ curl -k'))
specs = [
    dict(output=str(RD / 'image/4_emulation.png'), lang='text', start_line=1, hl_lines=sorted(set(h1)),
         title='Full-system QEMU (aarch64 virt, Debian 6.1.0-50-arm64 kernel + unmodified vendor rootfs), run %s: factory account, vendor image check, SSH login' % start,
         code=text1),
    dict(output=str(RD / 'image/5_emulation.png'), lang='text', start_line=1, hl_lines=sorted(set(h2)),
         title='Full-system QEMU, same run: curl -k download from the attacker HTTPS server; vendor wlc_upgrade accepts the backdoored image and starts the flash stage',
         code=text2),
]
for s in specs:
    sp = W / ('shots/' + pathlib.Path(s['output']).stem + '.json')
    sp.parent.mkdir(exist_ok=True)
    sp.write_text(json.dumps(s, indent=1))
    r = subprocess.run(['python3', SHOT, str(sp)], capture_output=True, text=True)
    print(pathlib.Path(s['output']).name, r.returncode, (r.stdout + r.stderr).strip()[-120:])
print('hl1', sorted(set(h1)), 'hl2', sorted(set(h2)))
