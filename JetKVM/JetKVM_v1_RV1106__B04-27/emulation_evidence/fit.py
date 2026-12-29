"""Read FIT external data and selected board properties. Never execute firmware on the host."""
from pathlib import Path
from struct import unpack_from
from hashlib import sha256

def tree(blob):
    magic, end, pos, names = unpack_from(">4I", blob)
    assert magic == 0xd00dfeed and end <= len(blob)
    nodes, stack = {}, []
    while pos < end:
        tok, = unpack_from(">I", blob, pos)
        pos += 4
        if tok == 9:
            return nodes
        if tok == 1:
            stop = blob.index(0,pos,end)
            stack.append(blob[pos:stop].decode())
            nodes["/".join(stack)] = {}
            pos = (stop + 4) & -4
        elif tok == 2:
            stack.pop()
        elif tok == 3:
            size, name = unpack_from(">II",blob,pos)
            pos += 8
            k = blob[names+name:blob.index(0,names+name,end)].decode()
            nodes["/".join(stack)][k] = blob[pos:pos+size]
            pos = (pos+size+3) & -4
        elif tok != 4:
            raise ValueError(tok)
    raise ValueError("incomplete tree")

def cstr(b):
    return b.rstrip(b"\0").replace(b"\0",b" / ").decode(errors="replace")

d = Path("_work/images")
for img in ("uboot", "boot"):
    data=(d/(img+".img")).read_bytes()
    idx=tree(data)
    print(img, cstr(idx[""].get("description",b"")))
    for node,props in idx.items():
        if "data-position" not in props: continue
        n=lambda k: int.from_bytes(props.get(k,b""),"big")
        a,s = n("data-position"),n("data-size")
        payload=data[a:a+s]
        assert len(payload)==s
        print(node,"start",hex(a),"bytes",s,"arch",cstr(props.get("arch",b"")),
              "compression",cstr(props.get("compression",b"")),"load",hex(n("load")),"entry",hex(n("entry")))
        h=idx.get(node+"/hash",{})
        if h.get("algo")==b"sha256\0":
            print("  SHA256",sha256(payload).hexdigest(),"matches FIT hash",sha256(payload).digest()==h.get("value"))
        if img=="boot" and node=="/images/fdt":
            (d/"device.dtb").write_bytes(payload)
            dt=tree(payload)
            for path,k in (("","model"),("","compatible"),("/chosen","bootargs"),("/chosen","stdout-path")):
                if k in dt.get(path,{}): print(" ",path,k,cstr(dt[path][k]))
        if img=="boot" and node=="/images/kernel":
            (d/"kernel").write_bytes(payload)
            print("  first 64 bytes",payload[:64].hex())
