#!/usr/bin/env python3
"""Minimal Lua 5.1 bytecode lister (header \\x1bLua\\x51) with lnum integer constants.

Usage: python3 -I lua51_disasm.py FILE [--strings] [--only NAME] [--raw]

Prints every function prototype with its constant table and instructions
(similar to `luac -l -l`), plus byte offsets of the code and of every
constant so the evidence can be located in the raw file.

Vendor flavour handled here (verified against the firmware's own
/usr/bin/lua, "Lua 5.1.5 (double int32)", run under qemu-aarch64):
  * sizeof(size_t) = 4, sizeof(lua_Number) = 8, integral flag byte = 4;
  * constant type 9 = integer constant (OpenWrt lnum patch, 4 bytes: int32);
  * standard Lua 5.1 opcode order (MOVE=0 ... VARARG=37).

--strings prints only the string constants of each function (one line per
function).  --only NAME restricts the listing to functions whose dotted
name contains NAME.  --raw also prints the 32-bit word of each instruction.
Read-only: the input file is never modified.
"""
import struct
import sys

OPNAMES = """MOVE LOADK LOADBOOL LOADNIL GETUPVAL GETGLOBAL GETTABLE SETGLOBAL
SETUPVAL SETTABLE NEWTABLE SELF ADD SUB MUL DIV MOD POW UNM NOT LEN CONCAT
JMP EQ LT LE TEST TESTSET CALL TAILCALL RETURN FORLOOP FORPREP TFORLOOP
SETLIST CLOSE CLOSURE VARARG""".split()
# op mode: 0 = iABC (default), 1 = iABx, 2 = iAsBx
MODE = {1: 1, 5: 1, 7: 1, 36: 1, 22: 2, 31: 2, 32: 2}
MAXARG_SBX = 131071
TYPES = {0: "nil", 1: "bool", 3: "number", 4: "string", 9: "int"}


class R:
    def __init__(self, data, end="<"):
        self.d = data
        self.p = 0
        self.end = end

    def raw(self, n):
        b = self.d[self.p:self.p + n]
        if len(b) != n:
            raise EOFError("truncated bytecode at 0x%x" % self.p)
        self.p += n
        return b

    def u8(self):
        return self.raw(1)[0]

    def i32(self):
        return struct.unpack(self.end + "i", self.raw(4))[0]

    def sz(self):
        return struct.unpack(self.end + "I", self.raw(4))[0]

    def num(self):
        return struct.unpack(self.end + "d", self.raw(8))[0]

    def str(self):
        n = self.sz()
        return self.raw(n)[:-1] if n else None


def read_k(r):
    k = []
    for _ in range(r.i32()):
        t = r.u8()
        off = r.p
        if t == 0:
            v = None
        elif t == 1:
            v = bool(r.u8())
        elif t == 3:
            v = r.num()
        elif t == 9:
            v = struct.unpack(r.end + "i", r.raw(4))[0]  # lua_Integer = int32 here
        elif t == 4:
            v = r.str()
            off = r.p - len(v) - 1 if v is not None else r.p  # first byte of the text (v lacks the NUL)
        else:
            raise ValueError("bad constant type %d at 0x%x" % (t, off - 1))
        k.append((t, off, v))
    return k


def load_func(r, parent_src=None):
    f = {}
    src = r.str()
    f["src"] = parent_src if src is None else src
    f["line"] = r.i32()
    f["lastline"] = r.i32()
    f["nups"], f["numparams"], f["vararg"], f["maxstack"] = r.raw(4)
    n = r.i32()
    f["code_off"] = r.p
    f["code"] = struct.unpack(r.end + "%dI" % n, r.raw(4 * n))
    f["k_off"] = r.p
    f["k"] = read_k(r)
    f["protos"] = [load_func(r, f["src"]) for _ in range(r.i32())]
    m = r.i32()
    f["lineinfo"] = struct.unpack(r.end + "%di" % m, r.raw(4 * m))
    f["locvars"] = []
    for _ in range(r.i32()):
        nm = r.str()
        f["locvars"].append((nm, r.i32(), r.i32()))
    f["upvals"] = [r.str() for _ in range(r.i32())]
    return f


def dec(i):
    return (i & 0x3F, (i >> 6) & 0xFF, (i >> 23) & 0x1FF, (i >> 14) & 0x1FF,
            (i >> 14) & 0x3FFFF, ((i >> 14) & 0x3FFFF) - MAXARG_SBX)


def kval(f, idx):
    if 0 <= idx < len(f["k"]):
        t, off, v = f["k"][idx]
        if t == 4:
            s = (v or b"").decode("latin-1").replace("\n", "\\n")
            return '"%s"' % (s if len(s) <= 48 else s[:45] + "...")
        return repr(v)
    return "K?%d" % idx


def rk(f, x):
    return ("K%d=%s" % (x - 256, kval(f, x - 256))) if x & 0x100 else "R%d" % x


def name_protos(f):
    """Map child index -> name from CLOSURE followed by SETGLOBAL/SETTABLE."""
    names = {}
    code = f["code"]
    for pc, i in enumerate(code):
        op, a, b, c, bx, sbx = dec(i)
        if op == 36 and pc + 1 < len(code):  # CLOSURE
            op2, a2, b2, c2, bx2, _ = dec(code[pc + 1])
            if op2 == 7 and a2 == a:  # SETGLOBAL
                names[bx] = kval(f, bx2)
            elif op2 == 9 and a2 == a and c2 & 0x100:  # SETTABLE, constant key
                names[bx] = kval(f, c2 - 256).strip('"')
    return names


def disasm(f, pc, raw=False):
    i = f["code"][pc]
    op, a, b, c, bx, sbx = dec(i)
    nm = OPNAMES[op]
    pre = "%08x  " % i if raw else ""
    if op in MODE:
        if op in (22, 31, 32):
            body = "%-9s %d  %d" % (nm, a, sbx)
            body += "  ; to %d" % (pc + 1 + sbx if op == 22 else pc + 2 + sbx)
        elif op == 36:
            body = "%-9s %d  %d  ; proto %d" % (nm, a, bx, bx)
        else:
            body = "%-9s %d  %d  ; %s" % (nm, a, bx, kval(f, bx))
    else:
        body = "%-9s %d  %d  %d" % (nm, a, b, c)
        if op == 6:
            body += "  ; R%d := R%d[%s]" % (a, b, rk(f, c))
        elif op == 9:
            body += "  ; R%d[%s] := %s" % (a, rk(f, b), rk(f, c))
        elif op == 11:
            body += "  ; R%d+1 := R%d ; R%d := R%d[%s]" % (a, b, a, b, rk(f, c))
        elif op in (23, 24, 25):
            body += "  ; %s %s %s%s" % (rk(f, b), ["==", "<", "<="][op - 23], rk(f, c),
                                        "  (skip next if cmp ~= A)" )
        elif op == 0:
            body += "  ; R%d := R%d" % (a, b)
        elif op == 3:
            body += "  ; R%d..R%d := nil" % (a, b)
        elif op == 2:
            body += "  ; R%d := %s%s" % (a, bool(b), "  skip next" if c else "")
        elif op in (12, 13, 14, 15, 16, 17):
            body += "  ; R%d := %s %s %s" % (a, rk(f, b), ["+", "-", "*", "/", "%", "^"][op - 12], rk(f, c))
        elif op in (18, 19, 20):
            body += "  ; R%d := %sR%d" % (a, ["-", "not ", "#"][op - 18], b)
        elif op == 28 or op == 29:
            body += "  ; R%d := R%d(%s)" % (a, a, ("R%d..top" % (a + 1)) if b == 0 else ("no args" if b == 1 else "R%d..R%d" % (a + 1, a + b - 1)))
            body += "  (%d results)" % (c - 1)
        elif op == 30:
            body += "  ; return %s" % ("no values" if b == 1 else ("R%d..top" % a if b == 0 else "R%d..R%d" % (a, a + b - 2)))
        elif op == 4:
            body += "  ; R%d := U%d" % (a, b)
        elif op == 8:
            body += "  ; U%d := R%d" % (b, a)
        elif op == 10:
            body += "  ; array %d, hash %d" % (b, c)
        elif op == 34:
            body += "  ; %s" % ("next word = block" if c == 0 else "block %d" % c)
        elif op == 21:
            body += "  ; R%d..R%d" % (b, c)
        elif op == 26:
            body += "  ; if not (R%d <=> %s) then skip next" % (a, "true" if c else "false")
        elif op == 27:
            body += "  ; if R%d <=> %s then R%d := R%d else skip next" % (b, "true" if c else "false", a, b)
        elif op == 33:
            body += "  ; R%d.. := R%d(R%d+1,R%d+2); R%d+3" % (a + 4, a, a, a, a)
        elif op == 37:
            body += "  ; R%d := ..." % a
    return pre + body


def listing(f, path, name, out, only=None, depth=0, raw=False):
    ind = "  " * depth
    w = (lambda s: None) if (only and only not in name) else out.write
    w("%sfunction <%s:%d,%d> %s (%d instructions, %d params, %d slots, %d upvalues, %d locals, %d constants, %d functions)\n" % (
        ind, path, f["line"], f["lastline"], name, len(f["code"]), f["numparams"],
        f["maxstack"], f["nups"], len(f["locvars"]), len(f["k"]), len(f["protos"])))
    w("%s; code @0x%x  constant pool @0x%x\n" % (ind, f["code_off"], f["k_off"]))
    for j, u in enumerate(f["upvals"]):
        w("%s; upvalue %d = %s\n" % (ind, j, (u or b"?").decode("latin-1")))
    for j, (nm, s, e) in enumerate(f["locvars"]):
        w("%s; local %d (%d-%d) = %s\n" % (ind, j, s, e, (nm or b"?").decode("latin-1")))
    for idx, (t, off, v) in enumerate(f["k"]):
        if t == 4:
            s = (v or b"").decode("latin-1").replace("\n", "\\n")
            s1 = s if len(s) <= 72 else s[:69] + "..."
            w("%s; K%-2d type=string @0x%-6x %r  (len %d)\n" % (ind, idx, off, s1, len(s)))
        else:
            w("%s; K%-2d type=%-6s @0x%-6x %r\n" % (ind, idx, TYPES.get(t, t), off, v))
    li = f["lineinfo"]
    for pc in range(len(f["code"])):
        ln = li[pc] if pc < len(li) else 0
        w("%s%4d  %s%s\n" % (ind, pc, ("[%d] " % ln) if li else "", disasm(f, pc, raw)))
    w("\n")
    names = name_protos(f)
    for idx, pf in enumerate(f["protos"]):
        cname = names.get(idx, "<anon@%d>" % pf["line"]).strip('"')
        listing(pf, path, "%s.%s" % (name, cname), out, only, depth + 1, raw)


def strings_only(f, name, out):
    out.write("function %s <%s:%d,%d>  (pool @0x%x)\n" % (name, f["src"], f["line"], f["lastline"], f["k_off"]))
    for idx, (t, off, v) in enumerate(f["k"]):
        if t == 4:
            s = (v or b"").decode("latin-1")
            out.write("  K%-2d @0x%-6x %r\n" % (idx, off, s if len(s) <= 90 else s[:87] + "..."))
    names = name_protos(f)
    for idx, pf in enumerate(f["protos"]):
        strings_only(pf, "%s.%s" % (name, names.get(idx, "<anon@%d>" % pf["line"]).strip('"')), out)


def main():
    argv = sys.argv[1:]
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    path = [a for a in argv if not a.startswith("--") and a != only][0]
    data = open(path, "rb").read()
    if data[:4] != b"\x1bLua" or data[4] != 0x51:
        sys.exit("not Lua 5.1 bytecode: %r" % data[:6])
    fmt, endian, sint, ssz, sins, snum, integral = data[5:12]
    if fmt or sins != 4 or sint != 4 or ssz != 4 or snum != 8:
        sys.exit("unexpected header %r" % data[5:12])
    r = R(data, "<" if endian == 1 else ">")
    r.p = 12
    sys.stderr.write("header: format=%d endian=%d int=%d size_t=%d instr=%d number=%d flag=%d\n" % (
        fmt, endian, sint, ssz, sins, snum, integral))
    top = load_func(r)
    if r.p != len(data):
        sys.stderr.write("warning: %d trailing bytes after top-level function\n" % (len(data) - r.p))
    if "--strings" in argv:
        strings_only(top, "main", sys.stdout)
    else:
        listing(top, path, "main", sys.stdout, only, 0, "--raw" in argv)


if __name__ == "__main__":
    main()
