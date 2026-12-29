#!/usr/bin/env python3
"""Make a readable excerpt of the PoC serial console log.

usage: python -I console_excerpt.py <run.console.log> <out.txt>
Every line is prefixed with its line number in the original log. Only PoC
lines (B16-23 markers, image headers, harness results, exit statuses) are kept;
the vendor trace layer prints a multi-line "[bt]" backtrace plus
"No registration for module_id=28" for every trace call because the trace
modules are not registered yet in the pre-main() phase. Those lines (and the
vendor rcS service start-up messages) are real output and remain in the
untouched log; here they are replaced by a count.
"""
import re
import sys

keep = re.compile(rb'(B16-23|^--- image|\[B16-HARNESS\]|mscc_vimage_stage2_check_tlv ->|^guest:|^--- switch_app exit status)')
noise = re.compile(rb'^\s*(\[bt\]:|ERROR: vtss_trace_global_module_lvl_get)')
src, dst = open(sys.argv[1], 'rb'), open(sys.argv[2], 'w')
out, skipped, in_poc, prev_was_result = [], 0, False, False
for n, raw in enumerate(src, 1):
    line = raw.rstrip(b'\r\n')
    if b'=== B16-23: exec /sbin/init' in line:
        in_poc = True
    if not in_poc:
        continue
    if b'B16-23 PoC: tampered' in line:
        # the echo of the tampered rcS arrives on the same serial line as an ntpd message
        line = line[line.index(b'B16-23 PoC: tampered'):]
    if keep.search(line):
        # "[B16-HARNESS] stage2 TLV ..." results continue on the next line after backtrace noise
        if prev_was_result and line.startswith(b' mscc_vimage_stage2_check_tlv'):
            out[-1] = out[-1].rstrip() + ' ' + line.decode('latin1').strip()
            continue
        if skipped:
            out.append('[%d lines omitted: vendor rcS service start-up / trace backtrace output]' % skipped)
            skipped = 0
        out.append('%4d  %s' % (n, line.decode('latin1')))
        prev_was_result = line.startswith(b'[B16-HARNESS] stage2 TLV')
    else:
        if prev_was_result:
            # continuation of the harness line: strip the backtrace that preceded it
            m = re.search(rb'mscc_vimage_stage2_check_tlv -> .*$', line)
            if m:
                out[-1] = out[-1].rstrip() + ' ' + m.group(0).decode('latin1')
                prev_was_result = False
                continue
        skipped += 1
if skipped and not out[-1].startswith('=== B16-23 PoC: done'):
    out.append('[%d lines omitted]' % skipped)
text = '\n'.join(out) + '\n'
# backtrace fragment that the serial line carries between the harness text and its result
text = re.sub(r'\[bt\]: \(0\)[^\[]*\[0x[0-9a-f]+\]', '', text)
if len(sys.argv) > 3:
    cmd = open(sys.argv[3]).read().strip()
    text = cmd[:cmd.index(' -append')] + ' -append ...\n' + text
dst.write(text)
print('wrote %s: %d lines' % (sys.argv[2], len(out)))
