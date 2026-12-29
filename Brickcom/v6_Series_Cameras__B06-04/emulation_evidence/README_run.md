# B06-04 固件全系统仿真记录

**部分启动成功，原厂 Web 服务可达，设备仍处于工程模式。** 服务器为 Tsinghua（manakaao），日期按服务器时间 2026-12-29 UTC+08:00 记录。所有实验在 `~/lab_runs/B06-04/` 内完成。5 台 QEMU 虚拟机逐台运行，首台 01:20:17 启动，末台 01:28:24 退出。以下均为历史记录，转发已关闭。

建议先看 `02-network/`。本轮只调整通用内核的挂载参数和虚拟网络，没有模拟厂商机型数据。顶层 `console.log`、`guest.log`、`netstat.txt`、`host-ss.txt`、`probes.txt`、`qemu.cmd`、`qemu.log`、`run.json` 都是该轮的逐字节副本。`summary.json`、`verification.txt` 汇总五轮，`boot.json` 单独保留指定小工具的结果。

## 实际到达的阶段

在 ARM virt 上启动 Debian Linux 6.1.0-50-armmp。`/lab-init` 用固件自带 BusyBox 加载匹配通用内核的 virtio 模块、配置网卡并启动旁路记录，然后 exec 原厂 `/squashfs_init`。原厂脚本安装 BusyBox 命令，调用 `/bin/linuxrc`、init 和 `/etc/init.d/rc.sysinit`，再运行 `/camera_bin/bin/bootinit`。串口显示 `GM8139 boot init process`，版本为 `v3.7.0.37R build 1`。主记录中 PID 1 仍为 squashfs_init，另有 linuxrc/init、adminmngr、eventmngr、mini_httpd 等。没有使用替代 HTTP 服务器。

| 主记录中的观测对象 | 证据及范围 |
|---|---|
| `eth0`、`lo` | 客体 `192.168.1.245/24` 和 `127.0.0.1`，见 `guest.log` |
| TCP 80 | `:::80`，PID 185 mini_httpd。仅转发服务器 `127.0.0.1:39429` 到客体 `192.168.1.245:80`，IPv4 请求成功到达 |
| TCP 23 | `:::23`，PID 172 telnetd，仅客体 netstat 观测 |
| UDP 14672 | `0.0.0.0:14672`，PID 199 easytest，后续快照出现，仅客体 netstat 观测 |
| `GET /` | 第 13、24、38、51 秒各一次，均为 `HTTP/1.1 401 Unauthorized`、`Server: mini_httpd`、`WWW-Authenticate: Basic realm=""`。curl 退出 0 表示收到响应 |

02 至 05 的 16 份响应均为 346 字节（含响应头），SHA-256 均为 `6389ce5dfb90cea4aa3c48b790509c631d9ba1515c1ffd94145e0fb782773136`。只对回环转发端口执行未带凭据的 `GET /`。已验证到 HTTP 认证提示，未登录、未请求其他路径、未提交升级。镜像内有 `/web/html/firmware_upgrade_config.html` 和 `/camera_bin/bin/fwupgrade`，文件存在不能证明页面可用或升级可完成。没有实际刷写存储、验证视频或正常工作模式。

## 样本、解包和首轮工具

`sample.fw` 长 18,052,801 字节，SHA-256 为 `bc6e4cee983eacaf5a3de2bf2124f981dd5f1fb8be26f4f9349c3b5564c5cba8`。按样本 60 字节外头、44 字节分段头和 0xff 分隔符分离出以下内容，四段正好覆盖余下文件。偏移按十进制计。

| 内容 | 数据起点 | 分段内数据字节数 |
|---|---:|---:|
| uImage_kernel | 104 | 2,721,936 |
| Brickcom.cab | 2,722,085 | 2,382,813 |
| Activex.cfg | 5,104,943 | 356 |
| rootfs.img | 5,105,344 | 12,947,456 |

`unsquashfs -offset 5105344` 提取 SquashFS 4.0、XZ、LE，有效字节 12,945,044。输出 1,277 个普通文件、95 个目录、69 个符号链接。CAB 仅用 7z 列目录，7z 提示 CAB 逻辑末尾另有 6,096 字节，已保留完整分段参与临时镜像打包，未执行插件。`layout.txt` 含文件清单、file、readelf -h/-A、解释器与依赖。BusyBox、bootinit、mini_httpd、netmngr 和 fwupgrade 都是 ARM 32 位小端 EABI5、ARMv5TE，解释器 `/lib/ld-uClibc.so.0`。原内核的 zImage 起点为 168，内嵌配置表明 Linux 3.3.0、ARCH_GM、FA726TE、`root=/dev/mtdblock2`、`init=/squashfs_init`、未启用 BLK_DEV_INITRD。已查本机 QEMU 机型表，未见匹配的 GM813x 板，因此未声称启动了原厂内核。见 `components.txt`、`binwalk.txt`、`kernel-scan.txt`、`arm-machines.txt`。

读取 `emu_boot_probe.py` 源码后，按 `commands.sh` 顶部所列命令在 `~/IotAgentQemu` 首先运行。返回码 1，`arch=armel`、`libc=uClibc`、`bus_mode=nvram`、`supported_by_substrate=true`、`web_daemon=""`、`outcome=NoWebDaemon`。未进入 QEMU，未分配 host_port，没有 HTTP 响应。检测路径包括 sbin、usr/sbin 下的 mini_httpd，未覆盖实际的 `/camera_bin/bin/mini_httpd`。工具在落盘 --json 前返回，因此核验 `boot.log` 是合法 JSON 后原样复制为 `boot.json`，见 `boot.status`。

## 手动 QEMU 过程

`qemu-system-arm` 10.2.1，TCG、virt highmem=off、Cortex-A15、1 核、512 MiB。内核和 virtio_mmio、failover、net_failover、virtio_net、virtio_console 模块来自 `~/datasets/kernels/arm_virt/`。将提取目录复制到临时目录，装入记录脚本和模块，按 root 所有者打包 newc initramfs，并在包中加入 console/null 设备记录。原始解包树不改动。未挂载宿主磁盘。QEMU 使用受限用户网络 `restrict=on`，仅配置一条 127.0.0.1 上的 TCP 80 转发。每轮使用临时端口，命令与采样时刻以对应目录为准。

| 轮次和 QEMU PID | 回环端口 | 本轮条件及结果 |
|---|---:|---|
| 01-vendor · 1482037 | 56181 | 原始 fstab，初始客体 10.0.2.15。固件重设为 192.168.1.245，转发目标失配。curl 一次重置、两次超时。`/proc` 挂载失败，无法根据本轮 netstat 判断是否监听 |
| 02-network · 1978424 | 39429 | 临时副本中 fstab 的 proc 参数由 defaults 改为 rw，虚拟网段改为 192.168.1.0/24，客体和转发目标均为 192.168.1.245。客体可采集进程与监听信息，4 次 401 |
| 03-profile · 3623598 | 53095 | 在 02 上补 /mnt/backup，临时 fw_printenv 只在按名查询 profile_name 时返回 FB-200Ne-V601。未观察到该分支标记，仍为 4 次 401 |
| 04-board · 380290 | 50615 | 模拟读出一组启动环境信息，含虚拟 MAC、参考机型、产品名和普通启动参数。按镜像链接把插件和配置放到 RAM 中的 /mnt/mtd/Activex.cab、Activex.cfg。看到多次无参读取，仍为 4 次 401 |
| 05-labid · 1225923 | 56669 | 在 04 条件下加入实验编号 LABB06040001，第 15、30、50、75 秒共 4 次 401，仍进入工程模式 |

机型目录 132 个文件含 1 份对照表，实际有 131 份机型配置。串口中的 GPIO 模块参数 `0x81A11105` 能匹配其中 7 份，详见 `profile-info.txt`。03 至 05 的 FB-200Ne-V601 只是按此选出的实验参数，不能据此推断真实设备型号。未改动厂商 ELF，也没有获得或复原原机持久化数据。

## 剩余阻塞和原始报错

* 01 的 `console.log` 显示 `proc: Unknown parameter 'defaults'`，客体出现 `netstat: /proc/net/tcp: No such file or directory`。curl 报 `curl: (56) Recv failure: Connection reset by peer` 和 `curl: (28) Operation timed out after 4002 milliseconds with 0 bytes received`。02 同时修正网络和挂载，未单独归因每次连接失败。
* 主记录 `console.log` 第 212 至 242 行含 `can't create /proc/sys/kernel/hotplug: nonexistent directory`、`run-parts: not found`、`mount: mounting /dev/mtdblock3 on /mnt/mtd failed: No such device`、`mount: mounting /dev/mtdblock4 on /mnt/backup failed: No such file or directory` 和 `Cannot access MTD device /dev/mtd0: No such file or directory`。03 以后即使补目录也没有相应闪存设备。
* 第 251、261、295 行分别为 `=== Enter Engineer Mode ===`、`Invalid Header!!!` 和 `[304]: Load Profile :failed`。可见 NVRAM 读入 0 字节并尝试恢复默认，系统没有可用的真实板级设置。不能只凭这些信息断定进入工程模式的唯一条件。
* 第 277 行起可见 `version magic '3.3.0 preempt mod_unload ARMv5 ' should be '6.1.0-50-armmp SMP mod_unload modversions ARMv7 p2v8 '`，原厂 init_module、I2C_Module、gpio_module 均为 `invalid module format`。通用内核、虚拟板与厂商驱动和外设不匹配。这条路线只能验证部分用户态兼容性。

## 日志和复跑

每轮 `console.log` 是 QEMU PL011 原始串口，包括内核和厂商程序。`guest.log` 经独立 virtio 端口记录 uptime、ps、ifconfig、netstat、/proc/net 和存储目录。`netstat.txt` 为客体输出片段，`host-ss.txt` 只检查当轮回环端口。`probes.txt` 含 curl 命令、输出及退出码，`getN.http` 和 `getN.stderr` 分别为逐次未修改的标准输出和标准错误。`qemu.cmd`、`qemu.log`、`run.json` 保存进程命令、错误、起止时间与退出状态。串口包含 NUL，可用 `grep -a` 阅读。`qemu.log` 中的信号 15 来自记录程序主动结束本轮。

在原服务器执行 `cd ~/lab_runs/B06-04 && bash out/commands.sh` 可顺序复跑。脚本检查样本散列，拒绝复用已有 _work，使用独立的 `out/replay-*` 保存结果。原机路径和工具版本见 `environment.txt`。已在临时副本复核解包、工具返回及五轮 initramfs 打包，见 `replay-check.log`。这次复核跳过了重复开机，日志中的临时复核路径会随 _work 删除。实际五轮虚拟机和探测的核验见 `verification.txt`。脚本记录的历史端口重跑时可能变化。

`sample.sha256` 与 `sample.check` 记录运行前后校验。`cleanup.txt` 和 `qemu.after.txt` 记录清理检查。共享服务器上其他 QEMU 任务仅保留 PID 和进程名，未向它们发送信号。
