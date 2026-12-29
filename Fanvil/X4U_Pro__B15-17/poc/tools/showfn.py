#!/usr/bin/env python3
"""Print the annotated listing (annot.py output) of one function or address range, without literal-pool noise.
usage: showfn.py <annotated listing> <function name | start end>
Literal-pool half-words that llvm-objdump mis-decodes as instructions are dropped heuristically."""
import re, sys
lines = open(sys.argv[1], errors='replace').read().split('\n')
addr_re = re.compile(r'^\s*([0-9a-f]+):\s+(.*)$')
NOISE = re.compile(r'^(cmp r[4-7], #|adds r\d, #|lsls r\d, r\d|movs r\d, r\d|ldr r\d, \[r\d, #|mov r\d, r\d|movs r[0-9a-z.]+, #|asrs r|eors r|ands r|ldrd|str r\d, \[r7|ldr\.w r\d, \[r7|str\.w r\d, \[r7|add r\d, r\d|add\.w r\d, r7|add\.w r3, r7|add\.w r0, r7|add\.w r1, r7|add\.w r2, r7|add\.w r4, r7|<unknown>|b\.n |b 0x[0-9a-f]+ <[a-zA-Z_]+\+0x[0-9a-f]+>$|ldr\.w r\d, \[r\d, #-|ldrb\.w|uxtb|uxth|sxtb|sxth|lsls r\d, r\d, #|lsrs r\d, r\d, #|rsbs r|adcs r|sbcs r|muls r|rors r|tst|cmn|mul r|mla|umull|smull|sdiv|udiv|ldrsh|ldrsh\.w|ldrh|strh|strb|strb\.w|clz|rev|rev16|revsh|rbit|cpsid|cpsie|dmb|dsb|isb|yield|wfe|wfi|sev|nop|bkpt|svc|udf|setend|cps|bbb|vldm|vstm|vpop|vpush|vadd|vsub|vmul|vdiv|vmov|vmrs|vmsr|vfma|vfms|vneg|vsqrt|vabs|vcmp|vcmpe|vceq|vcgt|vclt|vmul|vfma|vcvt|vldr|vstr|vpush|vpop|ldm|stm|ldmdb|stmdb|ldmia|stmia|ldmia|stmib|ldrd|strd|pld|pldw|pli|ldrex|strex|ldrexh|strexh|ldrexb|strexb|ldrex|strex|ldrexd|strexd|clrex|dmb|dsb|isb)')
if len(sys.argv) == 3:
    name = sys.argv[2]
    idx = [k for k, l in enumerate(lines) if re.match(r'^[0-9a-f]+ <' + re.escape(name) + r'>:$', l)]
    if not idx:
        sys.exit('no such function: ' + name)
    i = idx[0]
    end = len(lines)
    for j in range(i + 1, len(lines)):
        if re.match(r'^[0-9a-f]+ <', lines[j]):
            end = j; break
else:
    a, b = int(sys.argv[2], 0), int(sys.argv[3], 0)
    idx = [k for k, l in enumerate(lines) for m in [addr_re.match(l)] if m and a <= int(m.group(1), 16) < b]
    if not idx:
        sys.exit('no lines in range')
    i, end = idx[0], idx[-1] + 1
for l in lines[i:end]:
    m = addr_re.match(l)
    if not m:
        print(l); continue
    addr, ins = int(m.group(1), 16), m.group(2)
    if '->' not in ins and '<' not in ins and '[' not in ins and NOISE.match(ins) and not re.match(r'^(cmp(\.w)? r\d, (r\d|#)|b[lx]?\b|beq|bne|bls|bhi|bgt|blt|bge|bmi|bpl|bcc|bcs|push|pop|add(s)?(\.w)? sp|sub(s)?(\.w)? sp|add(s)? r7|cbz|cbnz)', ins):
        continue
    print('%6x  %s' % (addr, ins))
