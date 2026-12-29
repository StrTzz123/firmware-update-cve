#!/usr/bin/env python3
"""Minimal Java class-file disassembler (no JDK on the host).

usage: python -I jdis.py <Class.class> [method-name-substring ...]
Prints constant-pool-resolved bytecode, exception table and LineNumberTable.
"""
import struct
import sys
from pathlib import Path

NAMES = {}
_base = """nop aconst_null iconst_m1 iconst_0 iconst_1 iconst_2 iconst_3 iconst_4 iconst_5 lconst_0 lconst_1
fconst_0 fconst_1 fconst_2 dconst_0 dconst_1 bipush sipush ldc ldc_w ldc2_w iload lload fload dload aload
iload_0 iload_1 iload_2 iload_3 lload_0 lload_1 lload_2 lload_3 fload_0 fload_1 fload_2 fload_3 dload_0 dload_1 dload_2 dload_3
aload_0 aload_1 aload_2 aload_3 iaload laload faload daload aaload baload caload saload istore lstore fstore dstore astore
istore_0 istore_1 istore_2 istore_3 lstore_0 lstore_1 lstore_2 lstore_3 fstore_0 fstore_1 fstore_2 fstore_3 dstore_0 dstore_1 dstore_2 dstore_3
astore_0 astore_1 astore_2 astore_3 iastore lastore fastore dastore aastore bastore castore sastore pop pop2 dup dup_x1 dup_x2 dup2 dup2_x1 dup2_x2 swap
iadd ladd fadd dadd isub lsub fsub dsub imul lmul fmul dmul idiv ldiv fdiv ddiv irem lrem frem drem ineg lneg fneg dneg
ishl lshl ishr lshr iushr lushr iand land ior lor ixor lxor iinc i2l i2f i2d l2i l2f l2d f2i f2l f2d d2i d2l d2f i2b i2c i2s
lcmp fcmpl fcmpg dcmpl dcmpg ifeq ifne iflt ifge ifgt ifle if_icmpeq if_icmpne if_icmplt if_icmpge if_icmpgt if_icmple if_acmpeq if_acmpne goto jsr ret tableswitch lookupswitch
ireturn lreturn freturn dreturn areturn return getstatic putstatic getfield putfield invokevirtual invokespecial invokestatic invokeinterface invokedynamic
new newarray anewarray arraylength athrow checkcast instanceof monitorenter monitorexit wide multianewarray ifnull ifnonnull goto_w jsr_w""".split()
for i, n in enumerate(_base):
    NAMES[i] = n

U1 = {'bipush', 'iload', 'lload', 'fload', 'dload', 'aload', 'istore', 'lstore', 'fstore', 'dstore', 'astore', 'ret', 'newarray'}
S2 = {'sipush'}
CP2 = {'ldc_w', 'ldc2_w', 'getstatic', 'putstatic', 'getfield', 'putfield', 'invokevirtual', 'invokespecial', 'invokestatic', 'new', 'anewarray', 'checkcast', 'instanceof'}
BR = {'ifeq', 'ifne', 'iflt', 'ifge', 'ifgt', 'ifle', 'if_icmpeq', 'if_icmpne', 'if_icmplt', 'if_icmpge', 'if_icmpgt', 'if_icmple', 'if_acmpeq', 'if_acmpne', 'goto', 'jsr', 'ifnull', 'ifnonnull'}
NEWARRAY = {4: 'boolean', 5: 'char', 6: 'float', 7: 'double', 8: 'byte', 9: 'short', 10: 'int', 11: 'long'}


class R:
    def __init__(self, b):
        self.b = b
        self.p = 0

    def u1(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def u2(self):
        v = struct.unpack_from('>H', self.b, self.p)[0]
        self.p += 2
        return v

    def u4(self):
        v = struct.unpack_from('>I', self.b, self.p)[0]
        self.p += 4
        return v

    def raw(self, n):
        v = self.b[self.p:self.p + n]
        self.p += n
        return v


def parse(path):
    r = R(Path(path).read_bytes())
    assert r.u4() == 0xCAFEBABE
    minor, major = r.u2(), r.u2()
    n = r.u2()
    cp = [None] * n
    i = 1
    while i < n:
        tag = r.u1()
        if tag == 1:
            ln = r.u2()
            cp[i] = ('Utf8', r.raw(ln).decode('utf-8', 'replace'))
        elif tag == 3:
            cp[i] = ('Integer', struct.unpack('>i', r.raw(4))[0])
        elif tag == 4:
            cp[i] = ('Float', struct.unpack('>f', r.raw(4))[0])
        elif tag == 5:
            cp[i] = ('Long', struct.unpack('>q', r.raw(8))[0]); i += 1
        elif tag == 6:
            cp[i] = ('Double', struct.unpack('>d', r.raw(8))[0]); i += 1
        elif tag == 7:
            cp[i] = ('Class', r.u2())
        elif tag == 8:
            cp[i] = ('String', r.u2())
        elif tag in (9, 10, 11):
            cp[i] = ({9: 'Fieldref', 10: 'Methodref', 11: 'InterfaceMethodref'}[tag], r.u2(), r.u2())
        elif tag == 12:
            cp[i] = ('NameAndType', r.u2(), r.u2())
        elif tag == 15:
            cp[i] = ('MethodHandle', r.u1(), r.u2())
        elif tag == 16:
            cp[i] = ('MethodType', r.u2())
        elif tag == 18:
            cp[i] = ('InvokeDynamic', r.u2(), r.u2())
        else:
            raise ValueError('tag %d at %d' % (tag, i))
        i += 1
    return r, cp, minor, major


def make_resolver(cp):
    def utf(i):
        return cp[i][1]

    def cls(i):
        return utf(cp[i][1])

    def entry(i):
        e = cp[i]
        if e is None:
            return '<empty>'
        t = e[0]
        if t == 'Utf8':
            return e[1]
        if t in ('Integer', 'Float', 'Long', 'Double'):
            return repr(e[1])
        if t == 'Class':
            return cls(i)
        if t == 'String':
            return json_str(utf(e[1]))
        if t == 'NameAndType':
            return utf(e[1]) + ':' + utf(e[2])
        if t in ('Fieldref', 'Methodref', 'InterfaceMethodref'):
            c = cls(e[1]); nt = cp[e[2]]
            desc = utf(nt[2])
            if t == 'Fieldref':
                return '%s.%s:%s' % (c, utf(nt[1]), desc)
            return '%s.%s%s' % (c, utf(nt[1]), desc)
        return str(e)
    return entry


def json_str(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t') + '"'


def disasm(code, resolve):
    r = R(code)
    out = []
    while r.p < len(code):
        pc = r.p
        op = r.u1()
        nm = NAMES.get(op, 'op_%d' % op)
        if nm == 'tableswitch':
            pad = (4 - (r.p % 4)) % 4
            r.raw(pad)
            df = struct.unpack('>i', r.raw(4))[0]
            lo = struct.unpack('>i', r.raw(4))[0]
            hi = struct.unpack('>i', r.raw(4))[0]
            tgt = [struct.unpack('>i', r.raw(4))[0] for _ in range(hi - lo + 1)]
            out.append((pc, nm, 'default->%d, %d..%d -> %s' % (pc + df, lo, hi, [pc + t for t in tgt])))
        elif nm == 'lookupswitch':
            pad = (4 - (r.p % 4)) % 4
            r.raw(pad)
            df = struct.unpack('>i', r.raw(4))[0]
            np = struct.unpack('>i', r.raw(4))[0]
            pairs = []
            for _ in range(np):
                k = struct.unpack('>i', r.raw(4))[0]
                t = struct.unpack('>i', r.raw(4))[0]
                pairs.append('%d->%d' % (k, pc + t))
            out.append((pc, nm, 'default->%d, {%s}' % (pc + df, ', '.join(pairs))))
        elif nm == 'wide':
            wop = r.u1()
            wnm = NAMES[wop]
            if wnm == 'iinc':
                idx, c = r.u2(), struct.unpack('>h', r.raw(2))[0]
                out.append((pc, 'wide iinc', '%d by %d' % (idx, c)))
            else:
                out.append((pc, 'wide ' + wnm, str(r.u2())))
        elif nm in U1:
            v = r.u1()
            if nm == 'newarray':
                v = NEWARRAY.get(v, v)
            out.append((pc, nm, str(v)))
        elif nm in S2:
            out.append((pc, nm, str(struct.unpack('>h', r.raw(2))[0])))
        elif nm == 'ldc':
            out.append((pc, nm, r.u1(), True))
        elif nm == 'iinc':
            idx, c = r.u1(), struct.unpack('>b', r.raw(1))[0]
            out.append((pc, nm, '%d by %d' % (idx, c)))
        elif nm in CP2:
            out.append((pc, nm, r.u2(), True))
        elif nm in BR:
            v = struct.unpack('>h', r.raw(2))[0]
            out.append((pc, nm, '-> %d' % (pc + v)))
        elif nm in ('goto_w', 'jsr_w'):
            v = struct.unpack('>i', r.raw(4))[0]
            out.append((pc, nm, '-> %d' % (pc + v)))
        elif nm == 'invokeinterface':
            i, c, z = r.u2(), r.u1(), r.u1()
            out.append((pc, nm, i, True))
        elif nm == 'invokedynamic':
            i, z1, z2 = r.u2(), r.u2(), r.u2()
            out.append((pc, nm, i, True))
        elif nm == 'multianewarray':
            i, d = r.u2(), r.u1()
            out.append((pc, nm, i, True))
            out[-1] = out[-1][:3] + ('%s x%d' % (resolve(i), d),)
        else:
            out.append((pc, nm, ''))
    res = []
    for e in out:
        pc, nm = e[0], e[1]
        if len(e) == 4 and e[3] is True:
            res.append('%5d: %-16s #%d' % (pc, nm, e[2]) + ' ' * max(1, 8 - len(str(e[2]))) + '// ' + resolve(e[2]))
        else:
            res.append('%5d: %-16s %s' % (pc, nm, e[2]))
    return res


def main():
    path = sys.argv[1]
    want = [w for w in sys.argv[2:]]
    r, cp, minor, major = parse(path)
    resolve = make_resolver(cp)
    acc, this, sup = r.u2(), r.u2(), r.u2()
    print('// class file %s  version %d.%d' % (path, major, minor))
    print('// access 0x%04X this=%s super=%s' % (acc, resolve(this), resolve(sup)))
    ni = r.u2()
    for _ in range(ni):
        r.u2()
    # fields
    def attrs():
        n = r.u2()
        res = []
        for _ in range(n):
            name = resolve(r.u2())
            ln = r.u4()
            res.append((name, r.raw(ln)))
        return res
    nf = r.u2()
    for _ in range(nf):
        fa, fn, fd = r.u2(), r.u2(), r.u2()
        at = attrs()
        const = ''
        for name, data in at:
            if name == 'ConstantValue':
                const = ' = ' + resolve(struct.unpack('>H', data)[0])
        print('// field 0x%04X %s %s:%s%s' % (fa, resolve(fn), resolve(fd), '', const))
    nm = r.u2()
    for _ in range(nm):
        ma, mn, md = r.u2(), r.u2(), r.u2()
        mname = resolve(mn)
        at = attrs()
        if want and not any(w in mname for w in want):
            continue
        print()
        print('// method 0x%04X %s%s' % (ma, mname, resolve(md)))
        for name, data in at:
            if name == 'Exceptions':
                nx = struct.unpack_from('>H', data)[0]
                print('//   throws', ', '.join(resolve(struct.unpack_from('>H', data, 2 + 2 * k)[0]) for k in range(nx)))
            elif name == 'Signature':
                print('//   signature', resolve(struct.unpack('>H', data)[0]))
            elif name != 'Code':
                print('//   attr', name, len(data))
            if name != 'Code':
                continue
            c = R(data)
            ms, ml, mc = c.u2(), c.u2(), c.u4()
            print('//   Code max_stack=%d max_locals=%d code_len=%d' % (ms, ml, mc))
            lines = disasm(c.raw(mc), resolve)
            # exception table
            ne = c.u2()
            extab = []
            for _ in range(ne):
                s, e, h, t = c.u2(), c.u2(), c.u2(), c.u2()
                extab.append((s, e, h, resolve(t) if t else 'any'))
            # code attributes
            ca = attrs_c = []
            na = c.u2()
            for _ in range(na):
                an = resolve(c.u2())
                al = c.u4()
                ca.append((an, c.raw(al)))
            lnt = {}
            for an, ad in ca:
                if an == 'LineNumberTable':
                    q = R(ad)
                    for _ in range(q.u2()):
                        s_pc = q.u2()      # NB: evaluate separately (RHS-before-key rule)
                        lnt[s_pc] = q.u2()
                elif an == 'LocalVariableTable':
                    q = R(ad)
                    rows = []
                    for _ in range(q.u2()):
                        s, l, n_, d_, sl = q.u2(), q.u2(), q.u2(), q.u2(), q.u2()
                        rows.append('slot%d=%s' % (sl, resolve(n_)))
                    print('//   locals:', ', '.join(rows))
            last_line = None
            for ln in lines:
                pc = int(ln.split(':')[0])
                lno = lnt.get(pc)
                tag = ('[line %d]' % lno) if lno is not None and lno != last_line else ''
                if lno is not None:
                    last_line = lno
                print(ln + (('   ' + tag) if tag else ''))
            if extab:
                print('//   Exception table:')
                for s, e, h, t in extab:
                    print('//     %5d-%5d  handler=%5d  type=%s' % (s, e, h, t))


if __name__ == '__main__':
    main()
