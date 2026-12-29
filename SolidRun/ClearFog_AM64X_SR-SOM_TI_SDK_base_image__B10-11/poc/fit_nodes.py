#!/usr/bin/env python3
"""fit_nodes.py <file>... — list the node tree of FIT (flattened device tree) images with a stdlib parser and
report every node/property name containing 'sign' or 'key'. Verifies whether a U-Boot FIT carries signature
nodes (config/signature-*, key-name-hint, rsa,...) or only plain hash nodes."""
import struct, sys

def parse(d):
    magic, _t, off_struct, off_strings, _m, _v, _l, _s = struct.unpack(">8I", d[:32])
    if magic != 0xD00DFEED:
        raise ValueError("not an FDT (magic 0x%08x)" % magic)
    p, nodes, stack, hits = off_struct, [], [], []
    while True:
        tok = struct.unpack(">I", d[p:p + 4])[0]; p += 4
        if tok == 1:
            e = d.index(b"\0", p); name = d[p:e].decode("latin1"); p = (e + 4) & ~3
            stack.append(name); nodes.append("/" + "/".join(x for x in stack if x))
        elif tok == 2:
            stack.pop()
        elif tok == 3:
            ln, noff = struct.unpack(">II", d[p:p + 8]); p += 8
            e = d.index(b"\0", off_strings + noff); pname = d[off_strings + noff:e].decode("latin1")
            p += (ln + 3) & ~3
            if any(k in pname.lower() for k in ("sign", "key", "rsa", "algo", "value")):
                val = d[p - ((ln + 3) & ~3): p - ((ln + 3) & ~3) + ln]
                hits.append((nodes[-1], pname, ln, val[:12].hex()))
        elif tok == 4:
            pass
        elif tok == 9:
            break
    return nodes, hits

for f in sys.argv[1:]:
    d = open(f, "rb").read()
    off = d.find(b"\xd0\x0d\xfe\xed")
    nodes, hits = parse(d[off:])
    name = f.rsplit("/", 1)[-1]
    print("$ fit_nodes.py %s  (FDT magic at offset %d, %d nodes)" % (name, off, len(nodes)))
    for n in nodes:
        print("  " + n)
    kinds = sorted({p for _, p, _, _ in hits})
    print("  -> properties mentioning sign/key/rsa/algo/value: %s" % (kinds or "NONE"))
    print("  -> nodes with 'signature' in the name: %s" % ([n for n in nodes if "signature" in n.lower()] or "NONE"))
