// Early setup and passive guest observation for CH3HNAS on QEMU virt (B10-08 PoC stage).
// Derived from the Codex pass's early.go: same boot hand-off (modules, then exec of the firmware
// /sbin/init as PID 1). After the first snapshot it records the httpd identity and /tmp every 5 s.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func section(key string, data []byte) {
	fmt.Printf("\n---BEGIN %s---\n%s\n---END %s---\n", key, data, key)
}
func command(key, exe string, args ...string) {
	data, e := exec.Command(exe, args...).CombinedOutput()
	section(key, data)
	if e != nil {
		fmt.Println("[lab]", exe, e)
	}
}
func snapshot(idx int) {
	fmt.Println("[lab] snapshot", idx)
	command("ps", "/bin/ps")
	command("ifconfig", "/bin/ifconfig", "-a")
	command("netstat", "/bin/netstat", "-lnut")
	for _, n := range []string{"mounts", "net/tcp", "net/udp", "net/tcp6", "net/udp6"} {
		if data, e := os.ReadFile("/proc/" + n); e == nil {
			section(n, data)
		}
	}
	var info strings.Builder
	paths, _ := filepath.Glob("/proc/[0-9]*/fd/*")
	for _, f := range paths {
		target, _ := os.Readlink(f)
		if strings.HasPrefix(target, "socket:[") {
			proc := filepath.Dir(filepath.Dir(f))
			name, _ := os.ReadFile(proc + "/comm")
			fmt.Fprintln(&info, f, strings.TrimSpace(string(name)), target)
		}
	}
	section("sockets", []byte(info.String()))
	fmt.Printf("[lab] snapshot-%d-end\n", idx)
}

const tmpCmd = `for p in /proc/[0-9]*; do if [ "$(/bin/cat $p/comm 2>/dev/null)" = httpd ]; then /bin/grep -E '^(Name|Pid|PPid|Uid|Gid):' $p/status; fi; done; /bin/ls -la /tmp; for d in /tmp/*/.tempByMapower; do [ -d "$d" ] || continue; echo "== $d"; /bin/ls -la "$d"; echo "-- model:"; /bin/cat "$d/model" 2>&1; done`

func observe() {
	time.Sleep(10 * time.Second)
	snapshot(1)
	last := ""
	for i := 0; i < 72; i++ {
		data, _ := exec.Command("/bin/sh", "-c", tmpCmd).CombinedOutput()
		if string(data) != last {
			fmt.Println("[lab] tmpwatch", time.Now().Format("15:04:05"))
			section("tmpwatch", data)
			last = string(data)
		}
		time.Sleep(5 * time.Second)
	}
	fmt.Println("[lab] observations complete")
}

func main() {
	if len(os.Args) > 1 {
		switch os.Args[1] {
		case "watch":
			observe()
			return
		case "bind":
			e := syscall.Mount(os.Args[2], os.Args[3], "", syscall.MS_BIND, "")
			fmt.Println("[lab] bind", os.Args[2], os.Args[3], e)
			if e != nil {
				os.Exit(1)
			}
			return
		}
	}
	e := syscall.Mount("devtmpfs", "/dev", "devtmpfs", 0, "mode=0755")
	fd, err := syscall.Open("/dev/console", syscall.O_RDWR, 0)
	if err == nil {
		for i := 0; i < 3; i++ {
			syscall.Dup2(fd, i)
		}
		if fd > 2 {
			syscall.Close(fd)
		}
	}
	fmt.Println("[lab] devtmpfs", e, "console", err)
	for _, s := range []string{"/dev/pts", "/dev/shm", "/lab/cfg"} {
		os.MkdirAll(s, 0755)
	}
	for _, n := range []string{"virtio_mmio", "failover", "net_failover", "virtio_net", "virtio-rng"} {
		m, err := os.ReadFile("/lab/" + n + ".ko")
		if err != nil {
			fmt.Println(err)
			continue
		}
		var zero byte
		_, _, errno := syscall.Syscall(syscall.SYS_INIT_MODULE, uintptr(unsafe.Pointer(&m[0])), uintptr(len(m)), uintptr(unsafe.Pointer(&zero)))
		fmt.Println("[lab] insmod", n, int(errno))
	}
	os.Setenv("PATH", "/bin:/sbin:/usr/bin:/usr/sbin")
	c := exec.Command("/lab/early", "watch")
	c.Stdout = os.Stdout
	c.Stderr = os.Stderr
	if err := c.Start(); err != nil {
		fmt.Println("[lab] watch", err)
	}
	fmt.Println("[lab] exec firmware /sbin/init, pid", os.Getpid())
	if err := syscall.Exec("/sbin/init", []string{"init"}, os.Environ()); err != nil {
		panic(err)
	}
}
