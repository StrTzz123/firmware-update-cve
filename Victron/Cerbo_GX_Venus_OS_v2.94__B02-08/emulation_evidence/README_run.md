# B02-08 固件全系统仿真记录

2026-12-28 在 Tsinghua 服务器的 `~/lab_runs/B02-08/` 内执行。以下时间采用服务器时区 UTC+8。所有结果路径均相对于 `out/`。

**结论**　Venus OS v2.94 可以启动到 SysV 运行级别 5。QEMU 直接加载包中的 Linux 5.10.109-venus-8，原厂 `/sbin/init` 启动用户空间，串口出现登录后的提示符。主备分区版本检查完成，Web 首页和 Marine 页面均返回 HTTP 200。测试覆盖读版本和取页面，未刷写升级、切换启动槽、校验回滚、运行浏览器脚本或连接远程控制会话。

## 首先看这些文件

| 要确认的内容 | 原始记录或结果 |
| --- | --- |
| 解包、文件树、ELF 头与 ARM 属性 | [layout.txt](layout.txt)、[extract.log](extract.log)、[sample.sha256](sample.sha256) |
| 指定工具的初始失败 | [boot.log](boot.log)、[boot.json](boot.json)、[boot.exit](boot.exit) |
| 最终方案主记录 | [console.log](console.log)、[guest.log](guest.log)、[result.json](result.json)、[native/qemu.cmd](native/qemu.cmd) |
| HTTP 原始头与正文 | [probes.txt](probes.txt)、[首次首页](native/root-1.http)、[Marine](native/app.http)、[启动后复测](native/root-final.http) |
| 监听与转发 | [netstat.txt](netstat.txt)、[socket-owners.txt](socket-owners.txt)、[ss-host.txt](ss-host.txt)、[ss-after.txt](ss-after.txt) |
| 主备槽与验证 | [final-card.log](final-card.log)、[versions.txt](versions.txt)、[verification.txt](verification.txt)、[cleanup.txt](cleanup.txt) |
| 复跑和环境 | [commands.sh](commands.sh)、[environment.txt](environment.txt)、[firmware-config.txt](firmware-config.txt)、[内核配置](config-venus) |

## 启动过程

1. 用 `cpio -itv` 检查外层，再解出 `sw-description`、`venus-image-cerbosgx.ext4.gz` 和 `u-boot-sunxi-with-spl.bin`。gzip 解压得到 366,580,736 字节的 ext4，以 `debugfs rdump` 导出 13,925 个文件、目录和链接。普通账号恢复属主时报 `Operation not permitted while changing ownership`，原文见 extract.log。目录树用于分析。最终启动直接使用解压出的 ext4 字节，保留其中的权限、链接和属主。目标机标识为 `cerbosgx`，init、BusyBox、Hiawatha、PHP-FPM 和 SWUpdate 等均为 ARM ELF32 小端 EABI5 hard-float，动态加载器为 `/lib/ld-linux-armhf.so.3`。
2. 阅读 `emu_boot_probe.py` 源码，从 `~/IotAgentQemu` 按指定参数运行。工具判定 armhf、glibc，返回 `NoWebDaemon`、退出码 1，未启动 VM、未分配 host_port，也未发 HTTP 请求。工具的候选列表没有 Hiawatha，固件的 `S70hiawatha` 和配置文件则明确存在。此分支在写 `--json` 之前返回，因此校验标准输出是有效 JSON 后把 boot.log 原样复制为 boot.json，见 boot.json.source。后续成功结果单列在 result.json。
3. 第一轮 `virt/` 使用服务器的 Debian armmp 6.1.0-50 内核和完整根文件树重建的 initramfs。首次比对清单时，7z 将 ext4 内部日志显示成了 `[SYS]/Journal`，见 ramfs-first-error.log。排除此虚拟条目后逐项验证路径和文件大小，按 ext4 元数据恢复权限及属主。临时启动镜像去掉 ttyS0 getty 和数据分区挂载项，以 tmpfs 代替 /data，加载 virtio 后交给原厂 init。两个页面均为 200。没有备用设备，故出现 `Filesystem errors detected on backup rootfs`。BusyBox 不支持 `netstat -p`，本轮保留报错并回退到 `netstat -lntu`。
4. 第二轮 `h3-1/` 使用固件内核和虚拟 SD 卡。活动槽的临时副本增加诊断程序和 init 包装脚本，备用槽用原始镜像。虚拟机进入级别 5，两个页面均返回 200。没有 RTC 节点，HTTP 日期落在 1970 年。结束时采样显示 `e2fsck -nf /dev/mmcblk1p3` 尚在运行，未据此判定备用槽损坏。
5. 最终方案 `native/` 添加 QEMU 的 RTC 节点，直接运行原厂 init，不干预网卡地址和服务启动。将采集程序放在独立 /data，通过固件已有的 `rcS.local` 和 `rc.local` 钩子启动。第二串口只输出诊断，第一串口记录内核与原厂启动过程。原始主记录见 native/，常用文件在 out/ 顶层保留逐字节副本。采集脚本的初始版见 native/final-observe.sh，复跑版在读取进程状态后额外做一次 netstat。

## 最终方案的硬件和存储

- 包内 A20 设备树用于 Cerbo GX-S，QEMU 采用 `orangepi-pc` 的 H3 模型、1 GiB 内存、TCG、`maxcpus=1`。包内内核支持 SUN8I，未启用 ARCH_VIRT。由 [h3-final.py](h3-final.py) 生成匹配模拟板的精简设备树。地址依据本机 QEMU 的 [info mtree 输出](h3-machine.log)，中断和时钟编号参考 Linux v5.10 的 [H3/H5 设备树](https://github.com/torvalds/linux/blob/v5.10/arch/arm/boot/dts/sunxi-h3-h5.dtsi)、[时钟定义](https://github.com/torvalds/linux/blob/v5.10/include/dt-bindings/clock/sun8i-h3-ccu.h)及[复位定义](https://github.com/torvalds/linux/blob/v5.10/include/dt-bindings/reset/sun8i-h3-ccu.h)。使用 `-kernel` 跳过 SPL 和 U-Boot，未模拟实机引导环境。
- 根据更新包的目标分区和固件 fstab 构造 1 GiB 临时 SD 卡。p2、p3 各 380 MiB，起点分别为 4 和 384 MiB。p4 为扩展分区，p5 是起点 768 MiB、大小 192 MiB 的新建 ext4。尺寸和偏移是仿真选择。两个系统槽都写入同一份 v2.94，启动前对整个镜像长度做两次 `cmp`。挂载时启用 QEMU 快照。/data 以包内目录骨架初始化，附加诊断文件，没有实机持久数据。
- 主记录时段为 22:33:11 至 22:35:37，QEMU PID 1001730。console.log 第 102 行确认 RTC，第 116–123 行显示分区、只读根挂载和原厂 init，第 163 行进入级别 5，第 185–188 行启动 PHP-FPM 和 Hiawatha。第 201–210 行记录活动槽 1、备用槽挂载、两次 `20230412212730 v2.94` 以及 S98 之后的钩子。来宾时间约 91.74 秒时挂载了 p3。第 212 行出现固件默认串口提示符。主机标准输入接到 /dev/null，未通过串口输入命令。
- `/usr/bin/swupdate` 存在，`/etc/init.d/swupdate` 内容为 `# empty on purpose (no www)`。主备版本来自固件自身 scan-versions.sh。正常读取两个版本并不能验证写入、重启切换或回滚，也未观察到独立的升级 Web 监听。

## 网络和 HTTP

主记录中 eth0 通过来宾网络管理器获得 `10.0.2.15/24`，另有 `lo` 和 `ll-eth0`。QEMU 用户网络设置 `restrict=on`，只将服务器回环地址 `127.0.0.1:40463` 转到来宾 TCP 80。curl 关闭代理和配置文件，使用 HTTP/1.1，保留响应头与原始正文。三次请求退出码均为 0。下表时间为主机发起请求的时刻。

| 请求 | 时间 | 结果 | 正文字节 | 验证 |
| --- | --- | --- | ---: | --- |
| GET / | 22:33:58 | 200 OK | 13,465 | Remote Console on LAN，Hiawatha v10.10，PHP/7.4.28 |
| GET /app/ | 22:34:00 | 200 OK | 5,645 | Marine，与固件 `var/www/venus/default/app/index.html` 逐字节相同 |
| GET / | 22:35:37 | 200 OK | 13,465 | 主备检查完成后复测，正文 SHA-256 与首次相同 |

Hiawatha 的根路径在 sites-enabled 中重写为 /index.php，FastCGI 使用 `/var/run/php5-fpm.socket`。来宾的 `netstat -lntu` 与 /proc 的 socket inode 归属先后采集，服务启动时两个快照有时间差。主记录 guest.log 第 516–526 行是 netstat，第 708–724 行是稍晚的进程归属。仅 HTTP 端口做了主机转发，其他端口依据来宾内部记录，未测试外部可用性。

| 来宾端口 | 观察到的进程 | 证据 |
| --- | --- | --- |
| TCP 80 | hiawatha | netstat、PID 515、HTTP 响应 |
| TCP 7890 | gwsocket | netstat、PID 621 |
| TCP 5900 | gui | 稍后的 /proc 记录，PID 664 |
| TCP/UDP 53 | dnsmasq | 仅 127.0.0.1 和 ::1 |
| UDP 5353、5355 | avahi-daemon、llmnrd | IPv4 和 IPv6，另有 Python 进程绑定 UDP 5353 |
| UDP 1900、60622 | simple-upnpd | 稍后的 /proc 记录，60622 是该次观察值 |

## 仍存在的限制

- `EEPROM address unknown`、`Error configuring pin`、`cpufreq_init: failed to get clk: -2` 等来自未复现的板级设备和时钟。无线 AP 缺失，`dnsmasq: failed to create listening socket for 172.24.24.1: Cannot assign requested address`。以太网 HTTP 服务仍正常。
- 末次 svstat 显示 gui、localsettings、venus-platform、websockify-c 等已运行，dbus-digitalinputs、hostapd、venus-button-handler 等处于 down。服务进程存在不能证明其硬件功能或交互会话已可用。
- 仅使用仿真网络。每轮先等前一个 QEMU 退出，再启动下一轮。通过 Python 子进程句柄对本轮 VM 发送 SIGTERM 并等待退出，qemu.stderr 末尾会记录该信号。它反映采集结束，不代表发生内核崩溃。

## 复现

从客户端执行以下命令。默认重跑指定工具和最终方案。加 `all` 可按顺序重跑前两种环境及最终方案。脚本要求当前没有同名 _work，保留原始结果，每次将日志放在 `out/replay-XXXXXXXX/`。端口按轮次动态选择，查看各自 result.json。内核配置、环境与命令均在服务器上读取或执行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-08/out/commands.sh'
```

## 复跑结果与清理

在第一组实验退出且 _work 已删除后，按上面的默认命令重新解包并运行。整条命令退出码 0。第二次运行原厂 init 的时间为 22:36:43 至 22:39:02，QEMU PID 2999377。服务器仅转发 `127.0.0.1:33839` 到来宾 80。两个页面和启动后首页复测再次返回 200，正文哈希与主记录一致。两次的 [主记录验证](verification.txt) 和 [复跑验证](replay-IdWEvKqg/verification.txt) 均为 20/20。检查项由 verify.py 列出，范围限于该脚本实际检查的启动、文件、HTTP 和转发状态。

- [后期 netstat](replay-IdWEvKqg/netstat.txt) 进一步确认 GUI 的 TCP 5900 只绑定来宾 127.0.0.1，另见 0.0.0.0 上的 TCP 81。返回的[首页原文](replay-IdWEvKqg/native/root-final.http)第 124 和 126 行将端口和路径分别默认为 81 与 `websockify`。[来宾日志](replay-IdWEvKqg/guest.log)显示 websockify-c 已运行。81 在本次 /proc 采样之后才出现在 netstat 中，未直接按 PID 核实归属，也没有转发或连接该端口。
- [进程与端口](replay-IdWEvKqg/socket-owners.txt)还记录 simple-upnpd 绑定的 TCP 46689、33459、38035 及 UDP 55294、44749、44126。它们是本轮分配值。UDP 1900 也见 dbus-qwacs。后期 netstat 的原文另存 [netstat-late.txt](netstat-late.txt)。完整的[复跑命令输出](replay.log)、[串口](replay-IdWEvKqg/console.log)、[探测](replay-IdWEvKqg/probes.txt)和[退出检查](replay-IdWEvKqg/cleanup.txt)均保留。
- 两次清理均以 `pgrep -a qemu-system` 核对路径，任务实例剩余 0。无关实例只计数，未做处置。转发端口关闭，临时镜像与 _work 一起删除。样本 SHA-256 前后一致，为 `1b6ea34bfd676958f1e070dbf2965c4c1eb2a95cb01a046df09454d64de9eedc`。
