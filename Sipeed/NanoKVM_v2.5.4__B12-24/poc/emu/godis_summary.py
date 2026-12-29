import sys,re
seen=set()
for l in sys.stdin:
    m=re.search(r'^( +[0-9a-f]+)\s+(\S*)\s+.*?@(0x[0-9a-f]+) "(.*)"',l)
    if m:
        a=m.group(3)
        if a in seen: continue
        seen.add(a); print('   str',m.group(1).strip(),a,m.group(4)[:70])
    else:
        m2=re.search(r'^ +([0-9a-f]+)\s+(\S*)\s+.*-> (.*)$',l)
        if m2 and not re.search(r'morestack|gcWriteBarrier|duff|panic|deferreturn|runtime\.(newobject|convT|growslice|memequal|memmove|makeslice|slicebytetostring|stringtoslicebyte|concatstring|typedslicecopy|typedmemmove|wbMove|wbZero|makeSlice|goPanicIndex|panicSlice|gopanic|assertE2I|ifaceeq|efaceeq|mapaccess|mapassign|typeAssert|clampStackInuse|rand)|deferreturn|\+0x',m2.group(3)):
            print('   call',m2.group(1),m2.group(2).replace('/home/build/NanoKVM/server/','')[:40],m2.group(3).replace('NanoKVM-Server/','').replace('/home/build/go/pkg/mod/github.com/','')[:100])
