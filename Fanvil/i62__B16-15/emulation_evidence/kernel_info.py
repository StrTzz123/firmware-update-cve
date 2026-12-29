"""Read the uImage header and unpack its XZ stream for version identification only."""
from pathlib import Path
import lzma,struct,re,subprocess
fw=Path("sample.fw")
with fw.open("rb") as f:
    f.seek(372)
    h=f.read(64)
    assert h[:4]==bytes.fromhex("27051956")
    size,load,entry=struct.unpack_from(">III",h,12)
    assert 436+size==2296860
    stream=f.read(size)
print("uImage offset",372,"payload length",size,"load",hex(load),"entry",hex(entry))
dest=Path("_work/kernel.img")
unpacker=lzma.LZMADecompressor()
image=unpacker.decompress(stream,max_length=64*1024**2)
assert unpacker.eof
print("XZ output bytes",len(image),"trailing bytes",len(unpacker.unused_data))
dest.write_bytes(image)
print(subprocess.check_output(["file",str(dest)],text=True).strip())
for text in re.findall(rb"Linux version [ -~]{8,250}",image)[:1]:
    print(text.decode("ascii"))
