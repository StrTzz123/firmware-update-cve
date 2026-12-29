#!/usr/bin/env python3
"""Build the disassembly excerpt files (poc/disassembly/*.dis) and the screenshot specs (poc/shots/*.json)
for the B09-03 report from the real `dis` output of the vendor .pyc files and the captured serial console log.

usage: make_shots.py <report_dir> <dis_dir> <shot_py>
  <dis_dir>  : py2dis.py output (python2.7 vendor interpreter + marshal/dis, nothing executed)
The excerpts are the complete `dis` output for the quoted source lines (whitespace normalised, every line
carries its source line number). Console-log excerpts are clipped to 122 columns for the screenshot only.
"""
import json, os, re, subprocess, sys

RD, DIS, SHOT = [os.path.abspath(p) for p in sys.argv[1:4]]
os.makedirs(os.path.join(RD, 'poc', 'disassembly'), exist_ok=True)
os.makedirs(os.path.join(RD, 'poc', 'shots'), exist_ok=True)
os.makedirs(os.path.join(RD, 'image'), exist_ok=True)

INSTR = re.compile(r'^\s*(?:(\d+)\s+)?(>>\s*)?(\d+)\s+([A-Z_+]+)\s*(\d*)\s*(\(.*\))?\s*$')


def func_block(path, name):
    """All instruction lines of the code object called <name>, as (srcline, offset, text)."""
    out, on, last_src, depth = [], False, None, 0
    for line in open(path, encoding='utf-8', errors='replace'):
        m = re.match(r'^( *)== CODE (\S+)', line)
        if m:
            if on and len(m.group(1)) < depth:
                break
            on = m.group(2) == name
            depth = len(m.group(1))
            continue
        if not on:
            continue
        im = INSTR.match(line)
        if not im:
            continue
        if im.group(1):
            last_src = int(im.group(1))
        arg = (' ' + im.group(5) if im.group(5) else '') + (' ' + im.group(6) if im.group(6) else '')
        out.append((last_src, (im.group(2) or '') + im.group(3), '%-20s%s' % (im.group(4), arg.strip())))
    return out


def excerpt(path, name, lo, hi):
    """Complete dis output for source lines lo..hi (every instruction, nothing hidden)."""
    return [('%5d  %5s  %s' % (s, o, t)) for s, o, t in func_block(path, name) if lo <= s <= hi]


def write(name, lines):
    p = os.path.join(RD, 'poc', 'disassembly', name)
    with open(p, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    return p


def find(lines, *needles):
    """1-based indices of the excerpt lines that contain any of the substrings."""
    return [i for i, l in enumerate(lines, 1) if any(n in l for n in needles)]


def rng(a, b):
    return [[a, b]]


def clip(line, n=122):
    """Shorten an over-long console line for the screenshot only (marked; the log file is untouched)."""
    return line if len(line) <= n else line[:n] + ' ...[clipped]'


specs = []
SIA = os.path.join(DIS, 'lib_python2.7_site-packages_wg_wsc_sys_info_api.pyc.dis')
WST = os.path.join(DIS, 'bin_wg_system_task.pyc.dis')
V = 'validate_upgrade_file'

# ---- 1 + 2: the "validator" of the Web UI upload stage ---------------------------------------------
a = excerpt(SIA, V, 2076, 2094)
write('sys_info_api__validate_upgrade_file_2076-2094.dis', a)
specs.append(dict(
    output=os.path.join(RD, 'image', '1.png'), lang='text', start_line=1, code='\n'.join(a),
    hl_lines=find(a, 'get_package_type', '(DEB_PACKAGE)', "2 ('dpkg')", "3 ('-S')", '(returncode)', '(find)', 'SLICE+'),
    title='wg_wsc/sys_info_api.pyc validate_upgrade_file() source lines 2076-2094 (complete dis output of the shipped .pyc; col 1 = source line of sys_info_api.py)'))

skip = ['          ...   source lines 2098-2105 (dpkg-deb failure handling: log + return "Invalid upgrade file") not shown ...',
        '          ...   source lines 2112-2116 (APT_PACKAGE branch / unknown file type) not shown ...']
b = excerpt(SIA, V, 2097, 2097) + [skip[0]] + excerpt(SIA, V, 2106, 2110) + [skip[1]] + excerpt(SIA, V, 2117, 2117)
write('sys_info_api__validate_upgrade_file_2097-2117.dis', b)
specs.append(dict(
    output=os.path.join(RD, 'image', '2.png'), lang='text', start_line=1, code='\n'.join(b),
    hl_lines=find(b, "12 ('dpkg-deb')", "13 ('-W')", "14 ('--showformat=", '9 (our_name)', 'LOAD_FAST           10 (toks)', '(!=)', "'Incorrect .deb package file'", '20 (None)'),
    title='wg_wsc/sys_info_api.pyc validate_upgrade_file() source lines 2097-2117 = the ENTIRE check applied to an uploaded .deb: dpkg-deb -W, compare Package name, return None (complete dis output)'))

# ---- 3: the root-side installer --------------------------------------------------------------------
c = excerpt(WST, 'dpkg_install', 353, 364) + ['...'] + excerpt(WST, '_get_dpkg_install_cmd', 622, 628)
write('wg_system_task__dpkg_install_and__get_dpkg_install_cmd.dis', c)
specs.append(dict(
    output=os.path.join(RD, 'image', '3.png'), lang='text', start_line=1, code='\n'.join(c),
    hl_lines=find(c, 'get_package_type', '(DEB_PACKAGE', "4 ('dpkg')", "5 ('-i')", 'BUILD_LIST          3', '(execute_command)', "6 ('complete'"),
    title='bin/wg_system_task.pyc dpkg_install() lines 353-364 + _get_dpkg_install_cmd() lines 622-628 -> [dpkg, -i, package_file], nothing verified first (complete dis output)'))

# ---- 4 + 5: real full-system QEMU serial console transcript -----------------------------------------
log = os.path.join(RD, 'poc', 'emulation', 'console_full_system.log')
L = open(log, encoding='utf-8').read().split('\n')
wi = [i for i in range(3, 36) if 'CryptographyDeprecationWarning' in L[i]][0]
L[wi] = '[log line %d: CryptographyDeprecationWarning printed by the vendor pyOpenSSL egg, %d chars, omitted here]' % (wi + 1, len(L[wi]))
part1 = [clip(x) for x in L[3:36]] + ['... (log lines 37-53: the 1.0.0-attacker package is accepted the same way) ...'] + [clip(x) for x in L[53:60]]
specs.append(dict(
    output=os.path.join(RD, 'image', '4_emulation.png'), lang='text', start_line=1, code='\n'.join(part1),
    hl_lines=rng(1, 9) + find(part1, 'validate_upgrade_file      : None', '=> ACCEPTED', "'Incorrect .deb package file'", '=> REJECTED'),
    title='Full-system QEMU (qemu-system-x86_64 + KVM, Ubuntu 20.04 amd64 + vendor tree): serial console log lines 4-36 and 54-60 - vendor validator accepts the unsigned .deb (long lines clipped)'))
part2 = L[60:97]
specs.append(dict(
    output=os.path.join(RD, 'image', '5_emulation.png'), lang='text', start_line=1, code='\n'.join(part2),
    hl_lines=find(part2, 'Beginning Local Package', 'attacker postinst', '"state":"complete"', 'written by attacker postinst', 'over (9.9.9-attacker)', 'install ok installed'),
    title='Full-system QEMU: console log lines 61-97 - wg_event.sh -> wg_system_task.pyc installs the unsigned .deb as root; attacker postinst runs with uid=0; downgrade accepted'))

for i, sp in enumerate(specs, 1):
    jp = os.path.join(RD, 'poc', 'shots', '%d.json' % i)
    code = sp.pop('code')
    sp['code_file'] = jp + '.code'
    json.dump(sp, open(jp, 'w'), indent=1)
    open(sp['code_file'], 'w').write(code)
    r = subprocess.run([sys.executable, SHOT, jp], capture_output=True, text=True)
    print(os.path.basename(sp['output']), 'lines=%d' % code.count('\n'), 'maxlen=%d' % max(len(x) for x in code.split('\n')), 'hl=%s' % sp['hl_lines'], 'rc=%d' % r.returncode, (r.stderr or '')[-300:].strip())
