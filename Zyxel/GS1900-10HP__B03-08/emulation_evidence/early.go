// Minimal device setup and measurements for the Malta kernel. No service emulation.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func load(name string) {
	b, e := os.ReadFile("/lab/" + name)
	if e != nil {
		fmt.Println(name, e)
		return
	}
	opt := []byte{0}
	_, _, errno := syscall.Syscall(syscall.SYS_INIT_MODULE, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)), uintptr(unsafe.Pointer(&opt[0])))
	fmt.Println("[lab] init_module", name, errno)
}
func run(args ...string) {
	c := exec.Command(args[0], args[1:]...)
	c.Stderr = os.Stderr
	c.Stdout = os.Stdout
	if err := c.Run(); err != nil {
		fmt.Println("[lab]", args, err)
	}
}
func read(f string) string {
	b, err := os.ReadFile(f)
	if err != nil {
		return err.Error() + "\n"
	}
	return string(b)
}
func measure(stage string) bool {
	fmt.Println("\n=== BEGIN", stage, "===")
	fmt.Print("uptime: ", read("/proc/uptime"))
	run("/bin/ifconfig", "-a")
	run("/bin/ps")
	ids := map[string]string{}
	files, _ := filepath.Glob("/proc/[0-9]*/comm")
	for _, f := range files {
		proc := filepath.Dir(f)
		name := strings.TrimSpace(read(f))
		descs, _ := filepath.Glob(proc + "/fd/*")
		for _, d := range descs {
			link, err := os.Readlink(d)
			if err == nil && strings.HasPrefix(link, "socket:[") {
				ids[link[8:len(link)-1]] = filepath.Base(proc) + "/" + name
			}
		}
	}
	found := false
	for _, proto := range []string{"tcp", "tcp6", "udp", "udp6"} {
		f := "/proc/net/" + proto
		raw := read(f)
		fmt.Println("---", f)
		fmt.Print(raw)
		for _, line := range strings.Split(raw, "\n") {
			a := strings.Fields(line)
			if len(a) < 10 || !(a[3] == "0A" || strings.HasPrefix(proto, "udp") && a[3] == "07") {
				continue
			}
			parts := strings.Split(a[1], ":")
			if len(parts) != 2 {
				continue
			}
			port, err := strconv.ParseUint(parts[1], 16, 16)
			if err != nil {
				continue
			}
			fmt.Printf("[bound] %s addr=%s port=%d state=%s inode=%s pid/name=%s\n", proto, parts[0], port, a[3], a[9], ids[a[9]])
			if strings.HasPrefix(proto, "tcp") && port == 80 {
				found = true
			}
		}
	}
	fmt.Println("=== END", stage, "===")
	return found
}
func observe() {
	time.Sleep(7 * time.Second)
	found := measure("factory")
	if !found && strings.Contains(read("/proc/cmdline"), "lab_boa=1") {
		fmt.Println("[lab] direct /bin/boa -c /etc -d")
		c := exec.Command("/bin/boa", "-c", "/etc", "-d")
		c.Stderr = os.Stderr
		c.Stdout = os.Stdout
		if err := c.Start(); err != nil {
			fmt.Println("[lab]", err)
		} else {
			go func() { fmt.Println("[lab] Boa exit", c.Wait()) }()
		}
	}
	time.Sleep(6 * time.Second)
	measure("probe")
	time.Sleep(10 * time.Second)
	measure("final")
}
func main() {
	if len(os.Args) > 1 {
		observe()
		return
	}
	os.Setenv("PATH", "/bin:/sbin:/usr/bin:/usr/sbin:/lab")
	os.Setenv("HOME", "/")
	fmt.Println("[lab] Malta bootstrap, mounting proc and sysfs")
	for _, fs := range []string{"proc", "sysfs"} {
		path := "/proc"
		if fs == "sysfs" {
			path = "/sys"
		}
		if e := syscall.Mount(fs, path, fs, 0, ""); e != nil {
			fmt.Println("[lab]", e)
		}
	}
	load("mii.ko")
	load("pcnet32.ko")
	run("/bin/ifconfig", "lo", "127.0.0.1", "up")
	run("/bin/ifconfig", "eth0", "192.168.1.254", "netmask", "255.255.255.0", "up")
	out, err := os.OpenFile("/dev/ttyS1", os.O_RDWR|syscall.O_NOCTTY, 0)
	if err != nil {
		fmt.Println("[lab]", err)
		out = os.Stdout
	}
	c := exec.Command("/lab/early", "observe")
	c.Stdout = out
	c.Stderr = out
	if err = c.Start(); err != nil {
		fmt.Println("[lab]", err)
	}
	fmt.Println("[lab] exec /sbin/init (vendor BusyBox)")
	err = syscall.Exec("/sbin/init", []string{"init"}, os.Environ())
	panic(err)
}
