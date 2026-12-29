#!/usr/bin/env python3
"""Copy the raw B08-25 lab run records into poc/emu/evidence/ (nothing is edited, only selected).

usage: collect_evidence.py <lab_work_dir> <evidence_dir>
The lab work dir is produced by make_lab_inputs.sh + ns_run.sh (runs/<name>-install/, runs/<name>/)."""
import sys
from pathlib import Path

work, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=True)
run = work / 'runs'


def rd(p):
    return p.read_bytes().replace(b'\r', b'').decode('gbk', 'replace')


def wr(name, text):
    (out / name).write_text(text)
    print(f'{name}: {len(text.splitlines())} lines')


def output_part(p):
    """guest reports echo the executed command first; keep only what the command printed"""
    t = rd(p)
    return t[t.index('--- output ---') + len('--- output ---\n'):] if '--- output ---' in t else t


wr('lab-inputs.sha256', rd(work / 'lab-inputs.sha256'))
wr('namespace.txt', rd(run / 'run1' / 'namespace.txt') + '\n')
wr('install_and_boot_times.txt', ''.join(f'{n}: {rd(run / "run1" / n).strip()}\n' for n in (
    'install.start', 'install.end', 'boot.start', 'boot.ready', 'boot.end', 'boot.status') if (run / 'run1' / n).exists()))
wr('qemu-install.cmd', rd(run / 'run1-install' / 'qemu.cmd'))
wr('qemu-boot.cmd', rd(run / 'run1' / 'qemu.cmd'))
wr('install-console-tail.txt', '\n'.join(rd(run / 'run1-install' / 'console.log').splitlines()[-12:]) + '\n')
wr('run1_ttyS2.log', rd(run / 'run1' / 'ttyS2.log'))
wr('run1_cloud.log', rd(run / 'run1' / 'cloud.log'))
reports = sorted((run / 'run1' / 'reports').glob('*.txt'))
names = {  # report index -> file name in the evidence directory
    0: 'report_0_daemon_cycle_dpi_switch_only.txt',
    1: 'report_1_check_now_button_full_chain.txt',
    2: 'report_2_lab_error_heredoc.txt',
    3: 'report_3_negative_control_empty_package_rejected.txt',
    4: 'report_4_web_upload_unsigned_package.txt',
    5: 'report_5_web_confirm_panaos_replaced.txt',
    6: 'report_6_daemon_full_cycle.txt',
}
for p in reports:
    idx = int(p.stem.rsplit('_', 1)[1])
    name = names.get(idx, p.stem + '.txt')
    if idx == 2:
        continue  # 29 MB of base64 error lines from the broken first heredoc; not evidence
    wr(name, output_part(p))
