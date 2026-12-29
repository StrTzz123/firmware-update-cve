from pathlib import Path
import shlex,subprocess,time,json
o=Path("out")
line=next(x for x in (o/"vendor.sh").read_text().splitlines() if x.startswith("timeout "))
argv=shlex.split(line.split(" >out/")[0])[4:]
assert argv[0]=='qemu-system-aarch64'
argv[argv.index("file:out/vendor.console.log")]="file:out/vendor-event.console.log"
argv+=["-S","-qmp","stdio"]
(o/"vendor-event.cmd").write_text(shlex.join(argv)+"\n")
with (o/"vendor-event.stderr").open("wb") as e,(o/"vendor-event.jsonl").open("wb") as f:
    vm=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=f,stderr=e)
    t=time.monotonic()
    try:
        for action in ["qmp_capabilities","query-status","cont"]:
            vm.stdin.write((json.dumps({"execute":action})+"\r\n").encode())
        vm.stdin.flush()
        try:vm.wait(timeout=18)
        except subprocess.TimeoutExpired:
            print('18s timeout')
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:vm.wait(timeout=4)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
        print('pid',vm.pid,'exit',vm.returncode,'elapsed',round(time.monotonic()-t,2))
