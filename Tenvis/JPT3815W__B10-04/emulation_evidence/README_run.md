# B10-04 固件全系统仿真记录

在 Tsinghua 上，QEMU 全系统仿真已启动固件的 BusyBox init、nvram_daemon 和 GoAhead。来宾网卡 eth2 为 192.168.1.239/24，Web 入口为 TCP 81。未认证的 `GET /` 收到 `HTTP/1.1 401 Unauthorized` 和 HTTP Basic 认证提示。这里验证到认证入口，尚未登录、提交升级包或验证刷写和重启后的持久化。

**范围**　使用 Debian Malta 内核和原厂用户空间，补充了部分板级设备模拟。摄像头、音频、无线网卡、真实闪存和看门狗功能没有得到验证。该环境适合检查 Web 服务启动及未登录时的 HTTP 行为。

## 结果与证据

下列路径均相对于服务器上的 `~/lab_runs/B10-04/out/`。时间使用服务器本地时区 UTC+08，串口中方括号内的时间是来宾内核启动后的秒数。HTTP 日期保留服务器原始值。

| 阶段及记录目录 | 本机回环端口 → 来宾端口 | 观测结果 |
|---|---|---|
| 连接时已有的探针 `initial/` | 37853 → 80 | 连接时已在运行，待其自行结束后归档，未将它计入复跑次数 |
| 独立解包后复跑 `boot.json`、`boot.log`、`probe-console.log` | 41827 → 80，45441 → 443，41681 → 8080 | 38.14 秒，BootFail。工具进程退出码 0，JSON 的 ok 为 false。其他映射只表示 QEMU 配置 |
| 原厂 init `malta/stock/` | 49557 → 80 | 已进入 rcS，设备节点缺失，未见 nvram_daemon 常驻，GoAhead 等待后退出 |
| 模拟 NVRAM 与 GPIO `malta/model/` | 40117 → 81 | 两个守护进程都在，四次进程快照均停在 config-vlan.sh 及 switch clear，无 TCP 监听 |
| 适配交换机 `malta/flat/` | 52019 → 81 | 第 20 秒收到 401，来宾内核第 32.52 秒重启 |
| 复位键松开 `malta/idle/` | 34645 → 81 | 第 20 秒收到 401，来宾内核第 30.92 秒仍重启 |
| 补充按键、链路和看门狗模拟 `malta/keys/` | 37855 → 81 | 90 秒观察完成。第 10 秒连接重置，第 20、32、49、65、82、90 秒均收到 375 字节的 401 响应，随后由运行脚本停止 |

顶层 `boot.json` 是指定小工具的原始输出。顶层 `run.json`、`console.log`、`guest.log`、`probes.txt`、`netstat.txt`、`guest-ss.txt`、`host-ss.txt`、`sockets.tsv` 及 `qemu.argv` 取自 90 秒的 keys 轮次。各轮的实际启动参数、标准错误、两个串口、curl 和主机 ss 输出分别保留在各自目录。旧 PID 及映射端口只供核对历史日志。

- `console.log` 记录内核、init 和服务消息。可检索 `init started: BusyBox v1.12.1`、`'/etc_ro/rcS'` 和 `webs: Listening for HTTP requests at address 192.168.1.239:81`。
- `guest.log` 为另一串口上的原始进程、网卡、路由、套接字和文件描述符快照。固件中 `netstat: not found` 和 `ss: not found` 的错误也保留在内。`netstat.txt` 提取了来宾 /proc/net 原文。`guest-ss.txt` 使用主机 iproute2 ss 离线读取每次来宾快照，`host-ss.txt` 使用实时 ss 单独核对主机回环端口。
- `sockets.tsv` 以同次快照的 inode 关联进程，最后一列依次为名称、PID、FD。来宾启动 12.93 秒时已见 TCP 0.0.0.0:81 LISTEN。76.90 秒时，GoAhead 仍持有 TCP 81 和 UDP 10000、17900。UDP 仅记录绑定，未验证协议和响应。另见 ntpclient 的临时 UDP 59570 和对 192.168.1.1:53 的通信，后续快照已消失。未将这些临时端口列为服务。
- `probes.txt` 按时间列出 curl 命令和结果。`malta/keys/get-N.raw`、`get-N.err` 分别是 curl 标准输出和标准错误。顶层 `http.raw` 是该轮最后一次完整响应。响应头包含 `Server: IPCamera-Web` 和 `WWW-Authenticate: Basic realm="IPCamera_Web"`。未跟随跳转、使用凭据或访问其他 URL。
- `parameters.txt` 中记录了固件的默认网卡参数，以及 upgrade.asp、upload_firmware.asp 和上传 CGI 的静态文件信息。文件存在不能证明升级接口可用。

## 解包与启动环境

- 样本 SHA-256 为 `cf050974f09135272f0f1f9c4836ab568765cd3c71b78654f64ce2206e9ae251`。ZIP 内的 IPC_TVS_V2.7.24.bin 共 3,530,762 字节。该文件的偏移 8 为 MIPS uImage，72 为 LZMA 内核，917512 为小端 SquashFS-LZMA 3.0，文件系统长度 2,610,621 字节。
- `unsquashfs -s` 报 `FATAL ERROR: Can't find a valid SQUASHFS superblock`。binwalk 标为非标准签名。改用 7-Zip，返回 `Everything is Ok`，62 个目录、449 个文件项。按 `7z l -slt` 恢复模式及软链接，移除解压器产生的空设备占位文件。来宾挂载 devtmpfs。详见 `extract.log`、`squashfs-list.txt` 和 `layout.txt` 中恢复前后清单。
- `file` 和 `readelf -h` 显示 BusyBox、GoAhead、nvram_daemon 为 ELF32、小端 MIPS-II o32，加载器 /lib/ld-uClibc.so.0。GoAhead 入口 0x410dd0。原镜像含 Linux 2.6.21 和 Ralink RT5350 平台标识。本机 qemu-system-mipsel 只列出 malta 和 none，详见 `malta/machines.txt`。
- 自建启动使用 QEMU 10.2.1、Malta、24Kf、TCG、256 MiB、Linux 4.19.0-21-4kc-malta。将原 rootfs 打成 newc initramfs。在 /lab/early 中加载 mii 和 pcnet32，重命名 eth0 为 eth2，配置 lo 和 eth2 后 exec /sbin/init。PID 1 读取 /etc_ro/inittab 并执行 /etc_ro/rcS，再由固件运行 nvram_daemon、sbin/internet.sh、goahead。没有另启替代 HTTP 服务器。
- 使用 QEMU user 网络，restrict=on、ipv6=off，转发只绑定 127.0.0.1，未使用桥接或挂载宿主目录。自建 VM 每轮只映射一个 TCP 端口，UDP 未转发。所有自建轮次串行运行，进程超时后仅终止本轮的子进程。QEMU 参数中的 -no-reboot 让来宾重启可被直接观测。

## 失败过程与适配边界

1. 原始探针识别到 mipsel、uClibc、nvram 和 /bin/goahead。JSON 原因是 `no TCP listener on guest port 80`，请求报 `ConnectionResetError: [Errno 104] Connection reset by peer`。实际固件默认值来自 `/etc_ro/Wireless/RT2860AP/RT2860_default_esndt`，其中 `lan_ipaddr=192.168.1.239`、`web_port=81`。探针没有覆盖这个端口，后续原厂启动也证明只改端口还不足以启动。
2. stock 串口出现 `/dev/nvram: No such file or directory`、`/dev/gpio: No such file or directory` 和 `goahead: please execute nvram_daemon first!`。为此在临时 initramfs 加入 `malta/devices.c` 编译的设备适配库，通过 LD_PRELOAD 处理指向这些来宾设备的 ioctl。NVRAM 由原厂默认文件初始化，变动仅留在内存。没有实现真实 MTD、RF 或出厂分区。
3. model 虽有两个 PID 文件，但 `guest.log` 反复显示 `/bin/sh /sbin/config-vlan.sh 2 0` 和 `switch clear`。PCnet 网卡没有原板的交换机转发表。后续轮次将原始 switch 放在来宾 /lab/switch，/bin/switch 只对 clear 返回成功，其余命令转交原程序。此处理不能验证 VLAN 功能。
4. flat、idle 在服务开始监听后仍先输出 `To Reboot ....`、`GoAhead Shutdown ....`，随后出现 `Sending SIGTERM to all processes`，关机期间才记录 `sending SIGSEGV to goahead for invalid read access from 0000000c`，最后出现 `reboot: Restarting system`。时序不足以把重启归因于该 SIGSEGV。仅模拟复位键松开也未解决问题。keys 同时模拟两个按键松开、网线连接以及看门狗设备应答，此后在观察窗口内没有自行重启。尚未逐一分离这些因素。
5. 最终串口仍有 `insmod: rt2860v2_ap.o: module not found`、`ERROR opening V4L interface`、`**** INIT_Video failed  *****`、`i2scmd:open i2s driver failed (-1)...exit` 和 `sh: /usr/bin/p2pConfServer: not found`。另有启动早期的 /proc 尚未挂载、devpts 参数和无线命令报错。受限网络中出现 `time.nist.gov: Unknown host`。这些告警没有阻止本次 HTTP 响应。

## 复现方法

先通过 `ssh -o BatchMode=yes Tsinghua` 连接。在远端运行下列命令之一。每次新建 `out/replay-时间-PID/`，默认最终阶段观察 90 秒。工作目录须空闲，脚本检查 B10-04 进程和工作目录，退出时清理本次临时文件并对比样本哈希。

```bash
# 从样本复现指定探针和全部对照轮次
bash ~/lab_runs/B10-04/out/commands.sh full

# 只重建并复测最后的 Web 仿真配置
B10_SECONDS=120 bash ~/lab_runs/B10-04/out/commands.sh web
```

`malta/probe.sh` 保存了解包、架构检查及在 ~/IotAgentQemu 中执行探针的命令。探针复跑时先将日志隔离在 `out/malta/`，结束后将未修改的 JSON、日志和清单复制到 out 顶层。`malta/probe-qemu.sh` 为探针增加串口文件和受限网络。`malta/build-net.sh`、`build-dev.sh`、`launch.py`、`early`、`observe-long` 等负责构建和观测。工具版本、内核及关键文件哈希见 `environment.txt`。归档中的临时路径在结束后删除，复跑时应从 commands.sh 重新生成。

## 独立复验与收尾

删除首次工作目录后，执行上面的 120 秒 web 命令。记录保存在 `replay-20261229-042136-2632426/`。本轮 04:21:44 至 04:23:44（2026-12-29，UTC+08）使用 `127.0.0.1:55249 → 192.168.1.239:81`。第 10 秒收到连接重置，第 20、32、49、65、82、100、120 秒连续七次收到 HTTP 401，均为 375 字节。未发生重启。见该目录下 `keys/run.json`、`keys/probes.txt` 和 `keys/get-7.raw`。

复验中另执行 `python out/malta/check-image.py`，检查 guest.cpio 与重新解包的 rootfs，结果在复验目录的 `image-verification.txt`。386 项常规文件或软链接的内容一致，原 switch 按其在 /lab 下的新位置核对。该检查不涵盖真实设备节点或运行时内存状态。

`cleanup.txt` 记录了最终的 QEMU 及端口检查。这里只列其他任务的 PID 和可执行文件名，未干预这些进程。B10-04 已无在运行的虚拟机，临时目录已移除。样本运行前后的 SHA-256 一致。重新执行会分配新的回环端口。
