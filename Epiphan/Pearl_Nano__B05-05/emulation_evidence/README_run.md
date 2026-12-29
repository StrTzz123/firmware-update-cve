# B05-05 固件全系统仿真

## 结果

**原厂内核、原厂根分区和 BusyBox 用户空间已启动，Apache 首次设置页面可访问。** 原厂设备树无法直接完成串口验证，成功运行依赖 QEMU 专用设备树和临时 SD 卡。未验证物理板的引导链、音视频硬件或实际升级。

成功轮为服务器时间 2026-12-29 00:34:06 至 00:36:42（UTC+08），QEMU PID 475749，运行 155.56 秒。console.log 出现 `PLNXXXXXXXX login:`，init.log 末行是 `Sysinit complete`。guest.log 证实 /dev/mmcblk0p2 以只读 SquashFS 挂到 /.tmpfs/.root，/ 是可写 OverlayFS，/dev/mmcblk0p1 以只读 ext4 挂到 /boot。PID 1 为 init，另见 getty、afud、dbus-daemon、udhcpc、httpd 等进程。

### 来宾网络与服务

第二串口的第 0 组采样在来宾启动约 43.39 秒后看到了 sysinit.done。第 4 组（79.52 秒）首次看到 DHCP 地址，第 6 组（94.17 秒）看到 ffserver，第 8 组（108.29 秒）首次看到 httpd 监听。这些为采样时刻。开机后需等 Web 进程就绪，单凭宿主机端口处于 LISTEN 状态无法确认。

| 来宾地址和端口 | 进程 | 观察结果 |
|---|---|---|
| 10.0.2.15:80、192.168.255.250:80、127.0.0.1、127.0.0.2、127.0.0.4 的 80 | httpd | 转发至 DHCP 地址的 HTTP 请求成功。另一个地址为 eth0:rescue |
| 0.0.0.0:554、0.0.0.0:8000 TCP | ffserver | 只记录监听，未测试媒体流 |
| 127.0.0.1:40000 TCP | php-cli | 仅来宾回环 |
| 0.0.0.0:5353、0.0.0.0:35230 UDP | avahi-daemon | 本轮实测，35230 可能随启动变化 |
| 443 TCP | 未观察到 | 仅宿主有转发，未收到 TLS 响应 |

来宾 eth0 为 10.0.2.15/24，附加地址为 192.168.255.250/29。网卡使用 QEMU user 网络，restrict=on、ipv6=off，只在服务器的 127.0.0.1 上转发 45105→80、45106→443。netstat.txt 还保留了 BusyBox 的进程可见性提示和缺少 /proc/net/tcp6、/proc/net/udp6 的报错。未将其它服务暴露在宿主机上。

### Web 验证

- GET / 的前两次定时探测分别超时和连接重置。随后两次均返回 HTTP/1.1 302 Found。原始响应中的 Server 为 Apache，Location 为 http://127.0.0.1:45105/admin/passwords.cgi，响应体还包含 Apache 的 ErrorDocument 提示。
- 另一次 curl -iv GET / 也返回 302，含响应头共 555 字节。仅对同一回环端口的重定向目标执行一次 GET，返回 HTTP/1.1 200 OK，标题为 Reset passwords，UTF-8 HTML，含响应头和分块编码共 13118 字节。未提交任何表单，未设置密码、登录或上传固件。
- 45106 上的 HTTPS 首次超时，之后为 `curl: (35) Send failure: Broken pipe`。结合来宾 netstat，无证据表明 443 已开启。
- 所有定时 curl 命令及原始输出见 probes.txt。各次标准输出与错误分别是 http-N.raw、https-N.raw 和对应 .stderr。run.json 是定时采集摘要。额外两次 GET 的响应见 get-root.raw、get-landing.raw，首个请求的收发记录在 get-root.trace，退出码各在对应 .exit。get.sh 记录这两次请求的命令。上述地址只在本次运行期间可访问。

### 兼容性边界

- 原厂脚本查询的 GEM3 路径 ff0e0000 不存在，仿真使用 GEM0（ff0b0000）。最终 eth0 链路和 DHCP 均可工作。其余三个未连接的 GEM 出现在 qemu.log 的警告中。
- console.log 中有 `Could not read EXT_CSD from /dev/mmcblk0`、`Missing .pem file in storage` 以及音频输出不可用。init.log 报 `/dev/mmcblk0boot1: No such file or directory` 和 `Failed to parse machine info`。模拟 SD 卡缺少真实 eMMC 的硬件信息区，厂商脚本在此分支设定 restricted 标志。
- dmesg.log 中能看到设备树叠加失败（-22）和 MMC 命令超时（-110）。GPIO、LED、显示及视频采集硬件未完整模拟。不能据此推断实机升级、重启后持久性、证书或媒体处理行为。启动时 sysfs 与 debugfs 重复挂载报 busy，随后 /proc/mounts 已列出这两个挂载点。

## 样本与工具

本次在 Tsinghua 的 Linux 环境中运行。主机时间使用服务器时区 UTC+08，来宾的 RTC、系统时区和启动后秒数可分别见 console.log、init.log、samples.txt。版本和二进制校验值见 environment.txt。

- sample.fw 是 GNU tar，158556160 字节。SHA-256 见 sample.sha256。压缩包中 md5sum 列出的六个文件全部校验通过，见 manifest-check.txt。
- VERSIONS 标识为 Epiphan Video PearlNano，X3，4.24.7，修订号 261110_79698d4。包中含 BOOT.BIN、image.ub、rootfs.sfs、uEnv.txt、VERSIONS、md5sum 和 up2date.pre。
- rootfs.sfs 为 SquashFS 4.0，zstd 压缩。unsquashfs.log 记录解包数量。完整目录、链接、权限及主程序的 file 和 readelf 输出见 layout.txt。/sbin/init 链接到 BusyBox。BusyBox、httpd、configdb、afud 均为小端 ELF64 AArch64，动态加载器为 /lib/ld-linux-aarch64.so.1。
- image.ub 的 FIT 内含 ARM64 Image 和 Epiphan X3 DTB。fit.txt 记录其大小、配置与哈希。内核为 4.19.0-xilinx-v2019.2，内嵌 gzip 格式的 initramfs。kernel.config 来自此内核的 IKCONFIG。

## 启动经过

1. 阅读 emu_boot_probe.py 后在 ~/IotAgentQemu 调用指定 Python 和 GET /。工具识别 glibc、aarch64、/usr/sbin/httpd，但底层不支持此架构，返回 UnsupportedArch，退出码 1。该分支只把 JSON 打到标准输出，没有启动 VM、分配 host_port 或发送请求。boot.json 是 boot.log 的逐字节副本。手工仿真的结果单独保存在 run.json。
2. 直接加载原厂内核，绕过 BOOT.BIN、FSBL 和 U-Boot。QEMU xlnx-zcu102，TCG 四核 A53，2048 MiB。sd.py 在临时目录构造 512 MiB MBR SD 卡，用快照隔离来宾写入。p1 是 96 MiB ext4 模拟启动分区，放置除 rootfs.sfs 外的包文件。p2 从 100 MiB 偏移开始，直接写入原始 rootfs.sfs。这样模拟已安装系统，启动时不触发升级写盘。
3. 原厂 DTB 下观察到多项时钟请求失败和 Warning: unable to open an initial console.，最后一行为 Run /init as init process。22 秒后由 timeout 停止，退出码 124。此处只确认串口失去后续输出。见 native-console.log 和 native-qemu.log。另一次音频后端选项不兼容，原文见 audio-qemu.log，改用 -audio none。
4. board.py 保留原厂 CPU、中断、定时器、内存、串口和 RTC 等节点，裁掉未模拟的板载设备，采用固定时钟和 QEMU 第一块 GEM 网卡。board-console.log 显示 ttyPS0 和 eth0 注册成功，但在 arasan_zynqmp_set_tap_delay 调用中出现内核 Oops，随后反复等待 /dev/mmcblk0p1。该轮 32 秒超时。board-first.txt 记录设备树。
5. 把 SD 限为 25 MHz 并屏蔽高速模式后，原厂 initramfs 识别 mmcblk0 的 p1/p2，挂载 SquashFS、OverlayFS 并 switch_root，进入 BusyBox 启动流程。该轮未加采集脚本，43 秒后主动超时停止。见 board.txt、slow-console.log、slow-qemu.log。
6. 为读取来宾内部日志，增加 ttyPS1 和临时外部 cpio。init.diff 列出全部启动脚本变更，仅在易失的 OverlayFS 上放入采集脚本并在 inittab 中增加一行。最早两轮采集在 /dev/null 建立前失败，原文保存在 early/ 和 early2/，主动结束后重试。最终采集时机在 /etc/rc.sysinit 之后。未修改来宾 Web 程序、认证、出厂配置或自动启动服务列表，未在宿主机执行固件二进制文件。

## 日志、复现和清理

| 文件 | 用途 |
|---|---|
| qemu.cmd、run.json、qemu.log | 本次成功轮的完整命令、时间、子进程 PID、转发、定时探测和 QEMU 标准错误 |
| console.log、guest.log | 第一串口原始启动输出和第二串口原始采样。保留串口换行 |
| init.log、dmesg.log、processes.txt、network.txt、netstat.txt、web-log.txt | split.py 取各项最后一个完整样本。samples.txt 给出来宾时间和 guest.log 字节区间。日志目录不存在等提示按原样保留 |
| host-ss.txt、host-ss-after.txt | 服务器上两个转发端口运行中与退出后的 ss 输出 |
| qemu-before.txt、qemu-after.txt、verification.txt | 服务器有关进程快照及本次检查结果。其它任务可独立启动或退出 |

从工作机运行以下命令可在远端重建并再次仿真。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-05/out/commands.sh'
```

commands.sh 会检查原始样本哈希，使用临时 _work，另建 out/replay-时间-PID 保存重跑结果。未指定参数时只运行调整后的全系统仿真。加 --history 可先顺序重做原始设备树、SD 高速模式和降速的对照。加 --prepare-only 仅重做本样本的准备、工具判定和文件比对。原始操作在 ~/lab_runs/B05-05 下执行，重跑脚本使用多一层暂存目录，路径和时间戳会变化。优先选择 45105、45106，已占用时从 run.json 查看实际分配值。探测进程在约 155 秒后结束，机器负载会影响可用时间。成功轮的两次额外 GET 由独立 SSH 会话发出，重跑脚本在首次 HTTP 响应后调用 get.sh 执行。

已额外执行 --prepare-only 校验。首次比对中 file 输出了暂存链接类型，差异见 replay-first.diff。改用 file -L 后，第二次重建的 layout.txt、fit.txt、board-observe.txt、init.diff 均与本次一致，见 replay-check.log。两份 replay 目录只含准备阶段记录。

成功轮由采集进程向自己的 QEMU 子进程发送 SIGTERM 并等待回收，退出码 0。服务器回环端口已释放。用 pgrep -a qemu-system 核对，未残留 B05-05 实例，未操作其它任务的 VM。已删除 _work，sample.fw 的 SHA-256 前后一致。
