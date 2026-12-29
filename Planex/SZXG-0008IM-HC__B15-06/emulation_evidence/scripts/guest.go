package main

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

func cmd(bin string, args ...string) {
	c, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	a := exec.CommandContext(c, bin, args...)
	a.Stdout = os.Stdout
	a.Stderr = os.Stderr
	fmt.Println("+", bin, strings.Join(args, " "))
	if err := a.Run(); err != nil {
		fmt.Println("exit:", err)
	}
}
func read(f string) string {
	b, err := os.ReadFile(f)
	if err != nil {
		return err.Error()
	}
	return strings.TrimSpace(strings.ReplaceAll(string(b), "\x00", " "))
}
func state(s string) {
	fmt.Println("=== STATE", s, "===")
	fmt.Println("uptime", read("/proc/uptime"))
	fmt.Println(read("/proc/mounts"))
	fmt.Println(read("/proc/modules"))
	cmd("/bin/ifconfig", "-a")
	for _, p := range []string{"/var/system_ready", "/var/run/boa.pid", "/sqfs/bin/boa", "/webtmp/web/index.html"} {
		f, err := os.Stat(p)
		if err != nil {
			fmt.Println(err)
		} else {
			fmt.Println(p, f.Size())
		}
	}
	pp, _ := filepath.Glob("/proc/[0-9]*")
	for _, p := range pp {
		a := read(p + "/cmdline")
		if a != "" {
			fmt.Println(p, a, "wchan:", read(p+"/wchan"))
		}
	}
	fmt.Println("=== NET", s, "===")
	cmd("/bin/netstat", "-lntup")
	for _, p := range []string{"tcp", "tcp6", "udp", "udp6"} {
		fmt.Println("/proc/net/" + p)
		fmt.Println(read("/proc/net/" + p))
	}
	fmt.Println("=== END", s, "===")
}
func main() {
	os.Setenv("PATH", "/bin:/sbin:/usr/bin:/usr/sbin")
	if os.Getpid() == 1 {
		fmt.Println("=== B15-06 NIC and observer ===")
		cmd("/bin/insmod", "/lab/mii.ko")
		cmd("/bin/insmod", "/lab/pcnet32.ko")
		cmd("/bin/ifconfig", "lo", "127.0.0.1", "up")
		cmd("/bin/ifconfig", "eth0", "10.0.2.15", "netmask", "255.255.255.0", "up")
		ob := exec.Command("/lab/agent", "observe")
		ob.Stdout = os.Stdout
		ob.Stderr = os.Stderr
		if err := ob.Start(); err != nil {
			panic(err)
		}
		if _, err := os.Stat("/lab/preexpanded"); err == nil {
			for _, n := range []string{"sqfs.img", "modsqfs.img"} {
				fmt.Println("stage "+n, os.Rename("/"+n, "/lab/"+n))
			}
		}
		fmt.Println("=== exec original /init ===")
		panic(syscall.Exec("/init", []string{"/init"}, os.Environ()))
	}
	for i := 0; i < 150; i++ {
		if _, err := os.Stat("/proc/1"); err == nil {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	if _, err := os.Stat("/proc/1"); err != nil {
		fmt.Println("Observer mount /proc:", syscall.Mount("proc", "/proc", "proc", 0, ""))
	}
	if _, err := os.Stat("/lab/sqfs"); err == nil {
		for _, p := range []string{"sqfs", "modsqfs"} {
			fmt.Println("Observer bind /lab/"+p, syscall.Mount("/lab/"+p, "/"+p, "", syscall.MS_BIND, ""))
		}
	}
	time.Sleep(4 * time.Second)
	state("first")
	_, extra := os.Stat("/lab/extended")
	if extra == nil {
		for j := 1; j <= 3; j++ {
			time.Sleep(12 * time.Second)
			state(fmt.Sprintf("wait%d", j))
		}
	}
	time.Sleep(6 * time.Second)
	state("settled")
	time.Sleep(3 * time.Second)
	if _, err := os.Stat("/var/run/boa.pid"); err != nil {
		args := []string{"-c", "/etc", "-d"}
		if _, err := os.Stat("/lab/preexpanded"); err == nil {
			args = []string{"-c", "/home/"}
		}
		fmt.Println("=== Manual /bin/boa", strings.Join(args, " "), "===")
		f, _ := os.Create("/tmp/boa.out")
		c := exec.Command("/bin/boa", args...)
		c.Stdout = f
		c.Stderr = f
		if err := c.Start(); err != nil {
			fmt.Println(err)
		} else {
			fmt.Println("Manual Boa PID", c.Process.Pid)
			go func() { fmt.Println("Manual Boa exit", c.Wait()) }()
		}
		f.Close()
	}
	time.Sleep(5 * time.Second)
	f, err := os.Open("/tmp/boa.out")
	if err == nil {
		b := make([]byte, 1500)
		n, _ := f.Read(b)
		fmt.Println("Boa stdout/stderr (first 1500 bytes)", string(b[:n]))
		f.Close()
	}
	state("manual")
	if extra == nil {
		time.Sleep(10 * time.Second)
		state("final")
	}
}
