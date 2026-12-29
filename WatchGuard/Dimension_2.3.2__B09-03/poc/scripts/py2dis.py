# -*- coding: utf-8 -*-
# Python 2.7 bytecode dumper (static only: marshal.load + dis, never executes the code object).
# usage: python2.7 py2dis.py <file.pyc|file.py> [...]
import sys, marshal, dis, imp

MAGIC = imp.get_magic()

def walk(co, depth=0):
    ind = '  ' * depth
    args = co.co_varnames[:co.co_argcount]
    if co.co_flags & 0x04: args += co.co_varnames[co.co_argcount:co.co_argcount + 1] + ('*',)
    if co.co_flags & 0x08: args += co.co_varnames[co.co_argcount:co.co_argcount + 1] + ('**',)
    print '%s== CODE %s args=%s firstlineno=%d file=%s' % (ind, co.co_name, '(' + ', '.join(args) + ')', co.co_firstlineno, co.co_filename)
    print '%s-- names: %s' % (ind, ', '.join(co.co_names))
    consts = [c for c in co.co_consts if not hasattr(c, 'co_code')]
    print '%s-- consts: %s' % (ind, ' | '.join(repr(c)[:200] for c in consts))
    old = sys.stdout
    class W(object):
        def write(self, s):
            old.write(ind + s if s.strip() else s)
    sys.stdout = W()
    try:
        dis.dis(co)
    finally:
        sys.stdout = old
    print
    for c in co.co_consts:
        if hasattr(c, 'co_code'):
            walk(c, depth + 1)

for path in sys.argv[1:]:
    print '######## ' + path
    data = open(path, 'rb').read()
    if data[:4] == MAGIC:
        co = marshal.loads(data[8:])
        walk(co)
    else:
        # plain-text script: just print it with line numbers (vendor shell/python scripts)
        for i, line in enumerate(data.split('\n'), 1):
            print '%5d  %s' % (i, line)
