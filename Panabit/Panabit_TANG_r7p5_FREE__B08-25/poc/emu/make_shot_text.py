#!/usr/bin/env python3
"""Build the text shown in the emulation screenshots from the evidence files (selection only).

usage: make_shot_text.py <evidence_dir>"""
import sys
from pathlib import Path

ev = Path(sys.argv[1]).resolve()


def lines(name):
    return (ev / name).read_text().splitlines()


def between(ls, first, last=None, include_last=False, skip_first=False):
    """lines from the first line containing `first` up to (excluding) the next line containing `last`"""
    a = next(i for i, l in enumerate(ls) if first in l)
    b = len(ls) if last is None else next(i for i, l in enumerate(ls) if last in l and i > a)
    return ls[a + 1 if skip_first else a:b + 1 if include_last else b]


tty = lines('run1_ttyS2.log')
cloud = lines('run1_cloud.log')

# 4 - baseline of the unmodified vendor system + TLS control + attacker server view
part = ['# (1) guest hook output, ttyS2, boot of the installed system - vendor system, before any PoC step']
part += between(tty, 'Linux Panabit', '--- BASELINE')
part += between(tty, '--- BASELINE', '[md5 before]')
part += between(tty, '[md5 before]', '[upgrade dir]')
part += ['', '# (2) attacker DNS answer + TLS control with the vendor curl 7.68.0 (/usr/bin/curl)']
part += between(tty, '--- ATTACKER DNS', '--- CONTROL 2')
part += between(tty, '--- CONTROL 2', '--- POC A')[:8]
part += ['', '# (3) attacker side: request log of the fake cloud (self-signed certificate, CN=download.panabit.com)']
part += [l for l in cloud if 'fake cloud start' in l or 'conn#2 ' in l]
part += ['', '# (4) guest hook output, POC B as run at boot (only the DPI switch saved): the daemon did not survive']
part += between(tty, '--- POC B', '--- END POC B', include_last=True)
part = [l for l in part if 'command not found' not in l and l != '[sha256]' and l != '[resolve]']
(ev / 'run1_ttyS2_control.txt').write_text('\n'.join(part) + '\n')
print('run1_ttyS2_control.txt', len(part), 'lines, max', max(len(l) for l in part))

# 5 - daemon-only cycle (B4) and the "check now" entry point (B3)
b4 = lines('report_6_daemon_full_cycle.txt')
b3 = lines('report_1_check_now_button_full_chain.txt')
part = ['# (1) vendor daemon started by the vendor appctrl (as ajax_sys_news:83 does), then left alone;']
part += ['#     first cycle 120 s after start; switch "auto upgrade" is OFF (upgrade=0) - guest output']
part += b4
part += ['', '# (2) attacker side: requests of that cycle (fake cloud log, UTC; the guest clock shows UTC+8)']
i = next(i for i, l in enumerate(cloud) if 'b4_daemon.sh' in l)
part += cloud[i:i + 3]
part += ['', '# (3) same function through the web UI "check now" button path (ajax_sys_news:114):']
part += ['#     /usr/ramdisk/app/webui/bin/system_news_check get_dpi_news - guest output']
part += between(b3, '=== [B3]', '[saved switch state', skip_first=True)
part += between(b3, '[after ipe_monitor', None)
(ev / 'run1_daemon.txt').write_text('\n'.join(part) + '\n')
print('run1_daemon.txt', len(part), 'lines, max', max(len(l) for l in part))

# 6 - web upload chain
c2 = lines('report_4_web_upload_unsigned_package.txt')
c3 = lines('report_5_web_confirm_panaos_replaced.txt')
neg = lines('report_3_negative_control_empty_package_rejected.txt')
part = ['# (1) negative control: an empty file is rejected by the existence check (ajax_sys_upload:149-154)']
j = next(i for i, l in enumerate(neg) if '"code": 1' in l)
part += neg[j:j + 2] + ['(message = LANG_001: the archive has no "urlencode" entry)']
part += ['', '# (2) crafted package (poc/make_syspkg.sh): vendor tree + shell lines in etc/panabit.inf, no signature']
part += between(c2, '[factory default', '=== C1 login')
part += between(c2, '=== C1 login', None)
part += ['', "# (3) the browser's \"confirm\" button: action=upgrade_sys_yes -> ipe_monitor upgrade_system"]
part += c3
(ev / 'run1_web.txt').write_text('\n'.join(part) + '\n')
print('run1_web.txt', len(part), 'lines, max', max(len(l) for l in part))
