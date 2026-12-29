#!/usr/bin/env python3
"""Direct-call graph of an ARM32 binary, built from an `llvm-objdump -d` listing (read-only).

usage: callgraph.py <listing> <entry_vaddr> [<entry_vaddr> ...]

The binary is stripped, so functions are approximated by [BL target, next BL target)
ranges.  Only direct calls (bl / blx imm) are followed; `blx rN` sites are counted
and reported, because they cannot be resolved statically.
"""
import bisect, re, sys
from collections import defaultdict, deque

path = sys.argv[1]
entries = [int(a, 0) for a in sys.argv[2:]]
label = re.compile(r"^([0-9a-f]+) <(.*)>:\s*$")
insn = re.compile(r"^\s*([0-9a-f]+):\s+(.*)$")
bl = re.compile(r"^bl\s+0x([0-9a-f]+) <(.*?)>")

names, insns = {}, []
for line in open(path, errors="replace"):
    m = label.match(line)
    if m:
        names[int(m.group(1), 16)] = m.group(2)
        continue
    m = insn.match(line)
    if not m:
        continue
    addr, text = int(m.group(1), 16), m.group(2).strip()
    b = bl.match(text)
    insns.append((addr, int(b.group(1), 16) if b else None, b.group(2) if b else None,
                  text.startswith("blx") and not b))

starts = sorted({t for (_, t, _, _) in insns if t is not None} | set(names))
def func_of(addr):
    return starts[bisect.bisect_right(starts, addr) - 1]

calls, sites, indirect = defaultdict(set), defaultdict(list), defaultdict(int)
for addr, target, cname, is_indirect in insns:
    f = func_of(addr)
    if target is not None:
        calls[f].add(target)
        sites[target].append((addr, f))
    elif is_indirect:
        indirect[f] += 1

def reach(entry):
    parent = {entry: None}
    q = deque([entry])
    while q:
        f = q.popleft()
        for g in sorted(calls.get(f, ())):
            if g not in parent:
                parent[g] = f
                q.append(g)
    return parent

def fname(a):
    n = names.get(a, "")
    return "0x%x%s" % (a, (" " + n) if n else "")

verify = [a for a, n in names.items() if "eddsa" in n]
if not verify:
    raise SystemExit("no eddsa::verify import found in listing")
V = verify[0]
print("target import: %s" % fname(V))
for e in entries:
    parent = reach(e)
    ind = sum(indirect.get(f, 0) for f in parent)
    print("== entry %s: %d functions reachable by direct calls, %d unresolved `blx rN` sites"
          % (fname(e), len(parent), ind))
    if V in parent:
        chain, g = [], V
        while parent[g] is not None:
            f = parent[g]
            chain.append(([s for s, cf in sites[g] if cf == f][0], f, g))
            g = f
        chain.reverse()
        print("   path: " + " -> ".join(fname(f) for _, f, _ in chain) + " -> " + fname(V))
        for site, f, g in chain:
            print("     0x%05x  bl 0x%x   (in %s)" % (site, g, fname(f)))
        print("   RESULT: %s IS reachable from %s" % (names[V], fname(e)))
    else:
        print("   RESULT: %s is NOT reachable from %s by direct calls" % (names[V], fname(e)))
