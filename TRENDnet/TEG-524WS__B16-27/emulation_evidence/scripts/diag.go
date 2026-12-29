// Linux/mips. PID 1 loads only the two Malta network drivers, starts an
// observer on ttyS1 and execs the firmware's init. The observer is read-only.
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

func loadModule(path string) {
	b, err := os.ReadFile(path)
	if err != nil {
		fmt.Println(err)
		return
	}
	var arg byte
	_, _, r := syscall.Syscall(syscall.SYS_INIT_MODULE, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)), uintptr(unsafe.Pointer(&arg)))
	fmt.Println("[lab] init_module", path, int(r))
}
func show(path string) string {
	b, err := os.ReadFile(path)
	if err != nil {
		return err.Error()
	}
	return string(b)
}
func call(bin string, args ...string) {
	fmt.Println("$", bin, strings.Join(args, " "))
	out, err := exec.Command(bin, args...).CombinedOutput()
	fmt.Print(string(out))
	if err != nil {
		fmt.Println(err)
	}
}
func observe() {
	start := time.Now()
	for _, s := range []int{1, 5, 15, 30, 60, 90, 120} {
		time.Sleep(time.Until(start.Add(time.Duration(s) * time.Second)))
		fmt.Printf("\n=== t+%ds uptime %s", s, show("/proc/uptime"))
		call("/bin/ps")
		call("/bin/ifconfig", "-a")
		fmt.Println("<<<NETSTAT>>>")
		call("/bin/netstat", "-an")
		for _, n := range []string{"tcp", "tcp6", "udp", "udp6"} {
			fmt.Println("/proc/net/" + n)
			fmt.Println(show("/proc/net/" + n))
		}
		fmt.Println("<<<ENDNET>>>")
		if s == 1 || s == 15 {
			for _, p := range []string{"modules", "mounts", "mtd"} {
				fmt.Println(p, show("/proc/"+p))
			}
		}
		procs, _ := filepath.Glob("/proc/[0-9]*/comm")
		for _, p := range procs {
			if strings.TrimSpace(show(p)) == "ISS.exe" {
				d := filepath.Dir(p)
				fmt.Println(d, "ISS.exe wchan", show(d+"/wchan"), "stat", show(d+"/stat"))
			}
		}
		fmt.Printf("=== end %ds\n", s)
	}
}
func main() {
	if len(os.Args) > 1 && os.Args[1] == "observe" {
		observe()
		return
	}
	fmt.Println("[lab] Malta network setup")
	os.Setenv("PATH", "/bin:/sbin:/usr/bin:/usr/sbin")
	loadModule("/lab/mii.ko")
	loadModule("/lab/pcnet32.ko")
	console, err := os.OpenFile("/dev/ttyS1", os.O_WRONLY|syscall.O_NOCTTY, 0)
	if err != nil {
		fmt.Println(err)
		console = os.Stdout
	}
	c := exec.Command("/lab/start", "observe")
	c.Stdout = console
	c.Stderr = console
	if err = c.Start(); err != nil {
		fmt.Println(err)
	}
	for _, name := range []string{"/init", "/sbin", "/sbin/init", "/bin/init", "/bin/busybox", "/lib/ld-uClibc.so.0", "/lib/ld-uClibc-0.9.28.so", "/usr/bin/ISS.exe"} {
		st, err := os.Lstat(name)
		if err != nil {
			fmt.Println(err)
			continue
		}
		link, _ := os.Readlink(name)
		fmt.Println("[lab]", name, st.Mode(), st.Size(), link)
	}
	call("/bin/busybox", "uname", "-a")
	for _, name := range []string{"/init", "/sbin/init", "/bin/init", "/bin/busybox"} {
		fmt.Println("[lab] exec", name)
		fmt.Println(syscall.Exec(name, []string{"init"}, os.Environ()))
	}
	call("/lib/ld-uClibc.so.0", "/bin/busybox", "uname", "-a")
	time.Sleep(120 * time.Second)
}
