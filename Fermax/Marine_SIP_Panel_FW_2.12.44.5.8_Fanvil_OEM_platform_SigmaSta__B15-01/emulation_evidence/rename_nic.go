// Supply the br0 device name expected by I10V on the virtio interface.
package main
import ("syscall"; "unsafe"; "fmt")
func main() {
    s,e:=syscall.Socket(syscall.AF_INET,syscall.SOCK_DGRAM,0)
    if e!=nil {panic(e)}
    defer syscall.Close(s)
    var req [40]byte
    copy(req[:16],"eth0")
    copy(req[16:],"br0")
    _,_,err:=syscall.Syscall(syscall.SYS_IOCTL,uintptr(s),syscall.SIOCSIFNAME,uintptr(unsafe.Pointer(&req[0])))
    fmt.Println("[B15] rename eth0 to br0:",err)
}
