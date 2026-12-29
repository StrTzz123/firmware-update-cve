# B13-02 固件全系统仿真记录

2026-12-28，Tsinghua（manakaao），工作目录 `~/lab_runs/B13-02/`。时间以服务器 UTC 为准。通过 `ssh -o BatchMode=yes Tsinghua` 执行。

**结论**　QEMU ARM 全系统仿真两次启动原厂用户空间，SysV init 进入运行级别 3，e-RIC 启动并处理 HTTP 请求。使用自编译的 Linux 6.6.166 和模拟板级信息。原始 2.6.23.1 内核未能验证启动。HTTP 根路径重定向至 HTTPS，默认 curl 协商 TLS 失败，因此登录页和升级流程尚未验证。没有登录、上传、刷写或测试设备控制。

## 复跑结果

最终验证目录为 `replay-20261228T141906Z-1487378/vm/`。用 `commands.sh` 从原始样本重新解包，已启用 PL031 时钟。串口中 348 行应用包展开完成，499 行出现自动生成的 `/config/!system`，525 行 `INIT: Entering runlevel: 3`，546、554 行分别开始初始化固件与 Web 库，850–851 行分别出现 `starting network listener.` 和 `e-RIC server started.`。

| 来宾地址 | 进程证据 | 实测情况 |
|---|---|---|
| TCP 0.0.0.0:80 | eric，socket 1533 | 服务器 127.0.0.1:58439 转发。GET / 返回 HTTP/1.1 302 Redirect，Server 为 GoAhead-Webs，Location 为 https://192.168.77.10/ |
| TCP 0.0.0.0:443 | eric，1534 | 127.0.0.1:60419 转发。收到 Server hello 后，curl 报 (35) SSL routines::unsupported protocol。无 HTTP 响应正文 |
| TCP 0.0.0.0:22 | eric，1536 | 监听。日志显示初始化 libdropbear，未做协议验证 |
| TCP 127.0.0.1:23 | eric，1535 | 仅来宾回环监听，未做协议验证 |
| UDP 0.0.0.0:68 | dhcpcd，1231 | DHCP 客户端绑定 |
| UDP 0.0.0.0:161 | snmpd，1424 | SNMP 进程绑定 |
| UDP 0.0.0.0:623 | eric，1452 | BMC LAN 初始化后可见，未做 IPMI 功能测试 |

表中的 socket 号对应本次来宾 `/proc/net` 与 `/proc/<pid>/fd` 的 inode。多个线程会共享同一 socket。所有地址均来自隔离的单台来宾，eth0 为 192.168.77.10/24，lo 为 127.0.0.1。QEMU user 网络使用 `restrict=on`，仅转发 80、443 到服务器回环地址。宿主端口动态分配，各次不同，停机后已失效。没有跟随重定向访问外部地址。

第一次（启动后约 10 秒）HTTP 连接重置，不能据此判断服务失败。约 33 秒和 60 秒复测 HTTP 根路径。串口与 curl 结果分别保留，未调整宿主 TLS 策略。TLS 报错发生在协议协商阶段，不能据此确定支持的具体版本或证书状态。上一次成功运行见 `uboot/`，约 33、60、95 秒均为 302，该轮缺 RTC，响应日期为 1970 年。最终轮时钟已同步到 2026-12-28。

## 样本与启动路径

* `sample.fw` 共 4,896,090 字节，SHA-256 为 `0fb17eae66b4e4cef3ca1d4e0c9dafec71652e0b168450a93617f2fd1b5ee996`。7z 解出 `PX-1.5.13-11595-WUB.bin`。头部含 LARA、raritan、pdu。以分区边界和解压校验为准，忽略 file 对封装头的 OpenPGP 猜测。
* 从 BIN 的 0x40170 读取一个 gzip 流，止于 0x4cd4a4（不含），得到 6,379,520 字节 tar。基础层 248 项，另有 `appfs.tgz` 264 项。合并树用于识别。启动镜像从基础层另行生成，保留应用压缩包，由原厂 `rc.sysinit` 自行解开。文件清单、ELF 头、动态依赖、Web 和 BMC 包目录见 `layout.txt`，另见 `archive.txt`、`appfs.txt` 和 `platform.txt`。
* `/bin/init`、`/bin/busybox`、`/bin/eric` 是 ARM ELF32 小端、软件浮点，解释器为 `/lib/ld-uClibc.so.0`，uClibc 0.9.29。ELF flags 为 0x202。加载器和 libc 使用旧 ARM 系统调用编码。原厂 `/etc/inittab` 指向 `/etc/rc.sysinit` 和 `/bin/eric.sh`，后者拉起多功能程序 eric，Web 功能由 liberic_webs 提供。
* 先在 `~/IotAgentQemu` 执行给定工具和 `--probe "GET /"`。识别为 armel、uClibc、bus_mode none，退出码 1，结果 NoWebDaemon。该分支在创建 VM 和写 JSON 之前返回，故无 host_port、无响应。`boot.log` 是原始 stdout/stderr，`boot.json` 是从该日志逐字节复制的有效 JSON。`result.json` 单独记录后续手动启动结果。

## 失败记录与调整

下表目录均相对于 out。每次的 `run.log` 有实际参数、PID、探测时间和退出状态，`console.log` 和 `qemu.stderr` 分开保存。串口包含原始控制字符和并发进程交错的输出。进程返回码 0 无法单独证明固件正常启动。

| 目录 | 原始现象与判断 |
|---|---|
| vendor、vendor-retry | 原厂 uImage 标注 Linux-2.6.23.1，解压内核中有 Faraday KIRA100。QEMU 机型中未发现对应板。VersatilePB 第一次报 no default audio driver available，关闭音频后观察 12 秒仍无串口字节。板级或串口映射不匹配是可能原因，无法确定具体停点 |
| stock | 现成 Debian 6.1.0-50-armmp 未启用 OABI_COMPAT。执行 /bin/init 后出现 Attempted to kill init! exitcode=0x0000000b。更换兼容内核后同一用户空间可启动 |
| oabi | 开启 OABI 进入运行级别 3。sleep: Function not implemented，tar: unexpected end of file，随后缺 liberic_webs.so.1。原 /tmp 为 2 MiB，应用包 2,642,333 字节，搬移时空间不足。初次 netstat 的 -p 选项也不受支持 |
| time32 | 启用 COMPAT_32BIT_TIME，将来宾 /tmp 改为 16 MiB，改用 netstat -lntu。应用库完整，随后出现 Could not open device /dev/eric0 |
| board、clock | 按原厂 /etc/devices 注册字符设备主号 241，模拟 kira、pdu、production=0。只提供设备入口时报 Could not determine clock speed。加入 QEMU 62.5 MHz 计时后进到 registering port /dev/ttyS0 failed，观察到 UDP 68、161 |
| serial | 两个内部 PTY 代替 ttyS0/1，无宿主串口透传。可见 UDP 623，随后 BMC 初始化报告平台信息缺失并出现 Segmentation fault (core dumped)。未单独定位崩溃原因 |
| model、profile | 临时复制的 /dev/mtd1 在 init 后不可见。改由来宾 /etc/devices 建立指向 /lab/mtd1 的链接，型号可读，仍报 Failed to read from uboot env (mac) |
| uboot、最终复跑 | 根据固件中实际变量名使用 model、ethaddr、serial#。原默认环境不含三项。填入模拟配置后由固件生成系统配置，e-RIC 开始监听。最终又加入 PL031 RTC 和来宾 /dev/rtc 映射 |

首次裁剪源码编译时漏解 Kconfig 文件，原文在 `build.initial.log`。最终构建脚本改为完整解开源码。构建过程见 `prepare.log`、`oabi/build.log`、`build.log`、`board-build/` 和 `kernel.config`。

## 仿真边界

使用 QEMU virt、Cortex-A15、单核 TCG、512 MiB、virtio-net 和 RAM initramfs。来宾 /lab/start 挂载必要的虚拟文件系统、预置网卡、启动只在来宾运行的采样与 PTY 辅助进程，然后 exec 原厂 /bin/init。没有修改原厂 ELF、替换 Web 服务或静态托管页面。引导未执行 U-Boot。测试型号 DPXR8-15 选自样本支持列表，MAC 52:54:00:13:02:01 和序列号 LABB13020001 均为实验值，不能用于判定实物型号。

`board.c` 仅模拟平台标识和时钟，其他设备请求返回未支持。`model.py` 将样本原有默认环境复制到临时 256 KiB 文件末尾，填入三项实验值并计算标准环境 CRC。没有真实 MTD、JFFS2 持久化或升级写入能力。仍可见 I²C、看门狗、部分 iptables 规则、传感器、继电器与 Power CIM 报错。页面重定向只能证明 Web 入口工作，无法据此判断硬件控制、升级或掉电重启行为。

## 复现与证据

```sh
ssh -o BatchMode=yes Tsinghua 'bash "$HOME/lab_runs/B13-02/out/commands.sh"'
```

脚本默认使用 `runtime/` 中校验过的 ARM 内核和 Debian armel BusyBox 包，无需重新下载。每次新建 `out/replay-<UTC>-<PID>/`，本轮观察约 75 秒自动停机并删除本轮 _work。若 _work 已存在，脚本会拒绝覆盖。可选参数 `--rebuild` 使用 `prepare.sh` 中的清华镜像下载 Linux 6.6.166、flex 和 BusyBox，在 _work 内按 `build.sh`、`board.sh` 编译。未全局安装软件。默认路径已完整复跑，源码重建步骤本次分阶段运行。

* `extract.sh`、`pack.sh`、`guest-init.sh`、`serial.go`、`serial.sh`、`model.py` 和 `run_vm.py` 保存解包、构建和采集细节。早期失败分支使用的参数以各目录中实际命令为准。
* 顶层 `console.log`、`netstat.txt`、`probes.txt`、`host-ss.txt` 和 `run.log` 对应最终复跑。`netstat.txt` 是未改写的串口采样块，含 netstat、内核套接字表和进程映射。`probes.txt` 用文件名分隔各次 curl 输出，独立的 `curl-秒数-来宾端口.raw` 和 `.stderr` 为原始字节。空响应文件代表没有收到 HTTP 字节。
* `inputs.sha256`、`cleanup.txt` 和 `checksums.sha256` 用于核对输入、进程清理与归档。只管理本任务创建的 QEMU，其他任务的虚拟机未操作。
