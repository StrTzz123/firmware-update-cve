# B14-23 固件全系统仿真记录

## 结论

**部分启动成功。** 原厂 ARM64 内核在 QEMU virt 上未输出可见串口日志。换用 Debian ARM64 内核后，原厂根文件系统进入 BusyBox init，三分区挂载成功，厂商启动脚本返回，qdman、FRR 多个路由进程和 IPsec 可见。qdipc 在板级初始化失败后退出，qdman 报告缺失启动镜像元数据。末轮三次采样均未发现 80 或 443 监听，未获得 Web 页面或升级接口。本次只做启动和读取探测，未执行升级。

本目录顶层的串口、网络和探测结果均取自 `try5/`，`boot.json` 单独表示指定工具的首次结果。

## 样本和启动链

在 Tsinghua 的 `manakaao` 节点使用 `ssh -o BatchMode=yes Tsinghua` 运行。工作目录是 `~/lab_runs/B14-23/`，所有输出均在 `out/`。实验日期按远端 UTC 记录，见 `start.utc` 和 `end.utc`。

- `sample.fw` 为 QTech QSR-2200-10TBX-AC 1.2.2 升级包，SHA-256 为 `769c051bc656a540029e8df4fc04029a4bc106cabecc3873fa87e46f4b0ef72d`。
- ZIP 内唯一的 .bin 是 POSIX tar，含 Image、dtb、bootloader、METAINFO 和 OPTMETA。Image 的 ARM64 EFI zimg 包装内，gzip 流起点为 0x3290。解压得到 Linux 6.1.164-qsr_2200_10tbx_ac，内核偏移 0x12a8798 处的 XZ 流解出 209,504,256 字节的 newc CPIO，含 3,392 项。各层摘要见 `extracted.sha256`。
- `layout.txt` 收录原归档目录和主程序的 file、readelf -h 结果。BusyBox、qdman、qdipc 等均为 ELF64 AArch64 小端，动态解释器为 /lib/ld-linux-aarch64.so.1。主机无权创建字符设备，`extract.log` 记录 `cpio: dev/console: Cannot mknod: Operation not permitted`。QEMU 使用原始 CPIO 字节，保留了 /dev/console、所有权、权限和软链接。
- 原始 `/init` 挂载 devtmpfs 并执行 BusyBox `/sbin/init`，后者按 `/etc/inittab` 执行 `/qtech/start.sh`，再以 respawn 启动 `/qtech/qdman`。原脚本见 `startup.txt`。实验在追加的 initramfs 中覆盖 inittab，增加准备与采样动作和启动完成标记，见 `inittab.lab` 和 `guest.sh`。未改写厂商可执行文件、原厂 /init 和 start.sh。

## 逐次尝试

1. 在 `~/IotAgentQemu` 按指定命令对解包目录运行 `emu_boot_probe.py --probe "GET /"`。返回码 1，glibc、aarch64、web_daemon 为空，outcome 为 `UnsupportedArch`。该路径在创建 VM 和写 JSON 前就退出，无 host_port、readiness 或 HTTP 结果。`boot.log` 是原始输出，确认 JSON 有效后逐字复制为 `boot.json`。
2. 原厂内核直接引导 QEMU virt、Cortex-A57、GICv3，使用 QEMU 自动设备树。55 秒未见来宾串口字节，timeout 退出码 124，`native.log` 仅有 QEMU 的 SIGTERM 消息。原 DTB 为 baikal,bm1000、DW APB UART，原厂模块表列出 8250/DW，virt 提供 PL011，见 `hardware.txt`。串口不匹配可以解释无输出，不能据此判定原内核实际停在何处。
3. 补充 Debian 6.1.0-50-arm64 内核和同 ABI 的 101 个模块。`try1/` 首次拼接 CPIO 时输出缓冲区未刷新，出现 `Initramfs unpacking failed: invalid magic at start of compressed archive`。原始 /init 仍运行至 `Enter serial number:`。已停止该进程并在 `prepare.py` 加入刷新和魔数断言。
4. `try2/` 识别出三块 virtio 网卡及 mmcblk0p1–p3。来宾内格式化 ext3 较慢，约 52 秒后主动停止，后续改由服务器对新建的普通磁盘镜像按偏移预置两个 ext3 文件系统。
5. `try3/` 挂载三分区，使用固件自带工具完成首次初始化，观察到 IPsec 和 FRR。日志出现 `can't open logfile /var/log/frr/frr.log`。采样结束时 frrinit.sh 尚未返回，eth2 还未重命名。此时的端口和请求仅用作早期对照。
6. `try4/` 提前建立 FRR 可写的日志目录和文件。系统没有板卡版本时选用随包的 default-config-gt-0-0，延迟配置管理地址，等待 start.sh 返回。来宾第 84 和 107 秒都观察到 PID 508 的 qdman。其日志报告 `fs: stat /boot/boot_images_meta: no such file or directory`。HTTP 和 HTTPS 分别经 127.0.0.1 的 48103、60089 转发，均无响应正文。
7. `try5/` 在来宾临时挂载视图中为 `/sys/kernel/baikal-smc-hw-rev/hw_rev` 提供测试值 1.0，其余 /sys/kernel 项通过链接指向原 sysfs。原厂 start.sh 自行选择出厂配置，未提供虚构的升级元数据。补采 qdipc、qdsnic、qdman 及 FRR 日志，并延长末次采样等待时间。

## 最后一次启动的条件与观测

QEMU 10.2.1，TCG 全系统仿真，4 核 Cortex-A57、2 GiB RAM。由 QEMU 直接引导 Linux，未运行实机引导程序。Debian Bookworm ARM64 netboot 内核与内核软件包来自清华 Debian 镜像，在工作目录内下载并按发行版 SHA-256 清单核对。安装器 initrd 仅用于检查模块目录，未作为来宾根文件系统。未在服务器上安装软件包。模块清单和核对结果见 `modules.txt`、`debian-package.txt`、`debian.sha256` 和 `debian-check.txt`。

虚拟 SD 为新建的 512 MiB 普通文件，按固件 fstab 映射 /boot、/recovery 和 /storage，分别为 FAT32、ext3、ext3。虚拟盘只用于实验，缺少实机原有的持久数据。通过固件自带的 get_serial_cfg 和 get_macs_cfg 写入测试序列号 90000000000001423 和本地管理 MAC 基址 02:14:23:00:00:10。启动脚本自行完成首次初始化。两块数据网卡各接独立隔离网段，管理网卡使用 restrict=on，只有 HTTP 和 HTTPS 在服务器 127.0.0.1 临时转发。10.0.2.15/24 由采样脚本添加。

### 启动进度与故障

- 来宾时间 5.99 秒开始执行 /init，23.81、84.20、129.68 秒采样。最后两次均见 `/qtech/qdman` PID 526，末轮 PPid 1、8 线程、S 状态。单次睡眠状态不足以断言进程卡死。见 `console.log` 第 280、546、660、814、874–882 行。
- 适配内核无法提供原厂 6.1.164 的 baikal-smc-hw-rev、baikal-smc-flash、baikal-smc-watchdog、qdsa 模块，串口第 342–345 行保留 modprobe 失败原文。虚拟网卡队列、IRQ 与 LED 节点也与实机不同。提供版本值后仍缺板级设备。第 973–992 行及 `guest-qdipc.log`、`guest-qdsnic.log` 中先有 `hw_init: [error] failed to initialize board!`，随后为 `core initialization failed` 和 `signal 11 received`。末次 ps 未见 qdipc。
- `guest-qdman_init.log` 与第 994 行记录 `fs: stat /boot/boot_images_meta: no such file or directory`。升级包内的 METAINFO、OPTMETA 不足以还原已安装系统的启动分区。未将它们冒充 boot_images_meta。缺板卡支持和缺启动元数据都会影响本次仿真的代表性，现有日志无法把 Web 缺失单独归因于其中一项，也无法判断实机是否提供 Web。
- FRR 的 watchfrr 对 ldpd 重启失败，`guest-init.log` 有 `restart ldpd process 553 exited with non-zero status 1`。未将部分 FRR 进程的监听视为所有路由功能可用。

### 接口与端口

末次 `ip -br addr` 显示 eth0、eth1 均 DOWN，eth2 已由固件改名为 mgmt0，状态 UP。lo 为 127.0.0.1 和 ::1。来宾的非回环服务均只在隔离网络内观察，没有向服务器外部开放。

| 来宾地址 | 协议与端口 | 进程 |
|---|---|---|
| IPv4 和 IPv6 通配 | TCP 2623 | FRR mgmtd |
| IPv4 和 IPv6 通配 | UDP 500、4500 | IPsec charon |
| IPv4 和 IPv6 通配 | UDP 3784、4784 | bfdd |
| IPv6 通配 | UDP 7784 | bfdd |
| 127.0.0.1 | TCP 2601、2602、2604、2605、2608、2610、2616、2617、2619、2621 | zebra、ripd、ospfd、bgpd、isisd、nhrpd、staticd、bfdd、vrrpd、pathd |
| ::1 | TCP 2603、2606 | ripngd、ospf6d |

### 服务器本机探测

| 回环转发 | 请求与结果 |
|---|---|
| 127.0.0.1:55261 → 10.0.2.15:80 | HTTP/1.1 GET /，Host 为 192.168.0.1。curl 退出码 56，`Recv failure: Connection reset by peer`。 |
| 127.0.0.1:45413 → 10.0.2.15:443 | TLS ClientHello 后失败，curl 退出码 35，`Send failure: Broken pipe`。未发送应用层 GET。 |

两个 curl 标准输出均为 0 字节，无 HTTP 状态行。服务器 127.0.0.1 上的监听归属 QEMU PID 985616，随 VM 关闭而释放。

## 复现与证据

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B14-23 && bash out/commands.sh'
```

- 复现脚本依次执行解包、原工具、原内核与最终替代内核方案，每次只启动一台本实验 VM。复现对照组时使用 `B14_PROFILE=try4 bash out/commands.sh`。中途失败的版本仅保留记录。脚本会在 out/replay-时间戳-进程号 中新建输出，不覆盖本次结果。依赖当前镜像仍可取得记录中的文件，哈希或版本变化时会停止。
- 各轮的 `qemu.cmd` 为实际参数，依赖当时的临时文件。末轮 `console.log` 为原始串口字节，`qemu.stderr` 单独存放 QEMU 警告与终止信息。`dmesg.log`、`processes.txt`、`interfaces.txt`、`netstat.txt`、`unix.txt` 和 `guest-*.log` 从串口标记间直接截取。ss-1 至 ss-3 保存了三轮来宾 ss -lnutp。各服务日志为采样时的末 100 行。
- `forwards.json` 以目标端口为键，值为临时宿主端口。`host-ss.txt` 记录 QEMU 转发监听，`netstat.txt` 记录来宾监听。`probes.txt` 汇总命令及 curl 输出，`curl80.out/.err` 和 `curl443.out/.err` 分别保留原始标准输出与错误输出。`observed.json` 是提取的结构化观测，`vm.json` 记录 QEMU 进程和结束原因。
- 结束时按本实验 PID 和路径检查 `pgrep -a qemu-system`，保留匹配本实验的行。其他实验进程未操作。清理与摘要复核结果见 `cleanup.txt`、`pgrep.final` 和 `sample.verify`。
