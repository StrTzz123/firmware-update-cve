// Guest-only helpers for missing sleep applet and loading matching Malta NIC modules.
package main
import ("os"; "fmt"; "time"; "syscall"; "unsafe"; "strconv";"path/filepath";"strings")
func main(){
 if len(os.Args)<3 {os.Exit(2)}
 switch os.Args[1] {
 case "sockets":
    paths,_:=filepath.Glob("/proc/[0-9]*/comm")
    for _,p:=range paths {
      b,_:=os.ReadFile(p);name:=strings.TrimSpace(string(b))
      switch name {case "boa","inetd","polld","swctrl","initd","dispatcher.cgi":
        base:=filepath.Dir(p);w,_:=os.ReadFile(base+"/wchan");fmt.Println(base,name,"wchan="+string(w))
        fds,_:=filepath.Glob(base+"/fd/*")
        for _,fd:=range fds {target,_:=os.Readlink(fd);if strings.HasPrefix(target,"socket:") {fmt.Println(fd,target)}}
      }
    }
 case "sleep":
    n,_:=strconv.Atoi(os.Args[2]); time.Sleep(time.Second*time.Duration(n))
 case "insmod":
    b,e:=os.ReadFile(os.Args[2]); if e!=nil {panic(e)}
    params:=[]byte{0}
    _,_,errno:=syscall.Syscall(syscall.SYS_INIT_MODULE,uintptr(unsafe.Pointer(&b[0])),uintptr(len(b)),uintptr(unsafe.Pointer(&params[0])))
    if errno!=0 {fmt.Println(os.Args[2],errno);os.Exit(1)}
 }
}
