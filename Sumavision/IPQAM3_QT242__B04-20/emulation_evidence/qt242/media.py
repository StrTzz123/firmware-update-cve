from pathlib import Path as P
import os
def media(args):
    lab=P.cwd()
    tree=P(os.environ["TREE"]).relative_to(lab)
    names = [(tree.parent/"card.cfg",0x26f00000), (P(os.environ["APP"]+".gz").relative_to(lab),0x26000000)]
    if os.getenv('WITH_LOGIC'):
        names += [(tree/'QT242/vxWorks_romCompress.bin',0x26800000)]
        names += [(tree/'IPQAM_QT242/IPQAM_V30_4xGBE.rbf.gz',0x26200000),(tree/'IPQAM_QT242/ipqam_v30_duc_x_g.bin.gz',0x26600000)]
    if os.getenv('WITH_CONFIG'):
        names += [(P("out/qt242/fixture/boot.cfg"),0x26f01000)]
    for name,addr in names:
        assert name.is_file()
        args.extend(['-device',f'loader,file={name},addr={addr:#x},force-raw=on'])
