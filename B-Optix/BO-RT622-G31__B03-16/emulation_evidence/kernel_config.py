from pathlib import Path
import gzip
img=Path('_work/stock.Image').read_bytes()
start=img.index(b'IKCFG_ST')+8
end=img.index(b'IKCFG_ED',start)
cfg=gzip.decompress(img[start:end])
Path(__file__).resolve().with_name('stock.config').write_bytes(cfg)
