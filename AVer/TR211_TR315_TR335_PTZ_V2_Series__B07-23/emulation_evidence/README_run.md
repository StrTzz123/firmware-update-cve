# B07-23 固件 QEMU 仿真记录

**原厂系统未启动。** 升级包中的内核、根文件系统、应用分区和启动镜像均经过 AES-256 加密，未取得可挂载的厂商文件系统。已在清华服务器上启动通用 ARM64 Linux，读取升级包并运行包内原版 `7za`。原厂 init、Web 界面和升级接口均未运行，无法从本次结果推断真机提供的服务。

所有时间均为服务器时间（UTC+8）。工作目录为 `~/lab_runs/B07-23`。本记录中的相对文件链接均指向 `out/`。两次 QEMU 顺序执行，第二次为最终记录。

## 1. 样本和解包

- `sample.fw` 共 163,368,496 字节。SHA-256 为 `7526852a47673d162ed5c3ad81753f07cc054c38ea2de5bf3d0bb8ad255737f6`，清理后复核一致。
- 外层 ZIP 含版本说明 PDF 和 `0.0.0000.78.dat`。该 DAT 是 GNU tar，含 `update/ISP/Bin`、`update/ISP/Kernel` 等。`version.txt` 记录版本 `0.0.0000.78`，`product.sh` 中可见 `s311`。
- 可读的 `thanos`、`7za`、`reboot`、`stop_watchdog` 均为 ELF64、小端、AArch64，动态解释器为 `/lib/ld-linux-aarch64.so.1`。此架构判断来自升级工具。没有读取到原厂 init 或 Web 主程序。完整文件清单、`file`、`readelf -h`、解释器和依赖见 [layout.txt](layout.txt)。
- 宿主 `7z l -slt` 与虚拟机内原版 `7za l -slt` 的列表一致。下表字节数来自 ZIP 元数据，未验证内层文件系统格式或可挂载性。

| update/ISP/Kernel | 归档内条目 | 声明解包字节数 | 方法 |
| --- | --- | ---: | --- |
| rootfs.dat | rootfs.rw.ext4.bin.raw | 145550924 | AES-256 Deflate |
| appfs.dat | appfs.ext4.emmc.bin.raw | 167739016 | AES-256 Deflate |
| ramdisk.dat | rootfs.ramdisk.bin.raw | 19531543 | AES-256 Deflate |
| kernel.dat | Image.bin | 2873466 | AES-256 Store |
| fdt.dat | nvt-evb.bin | 138015 | AES-256 Deflate |
| atf.dat | atf.bin | 28960 | AES-256 Deflate |
| uboot.dat | u-boot.bin | 486416 | AES-256 Deflate |

未提供口令。普通非交互解包 `rootfs.dat` 时，7z 退出码为 2，产生的文件为 0 字节，未用作磁盘。见 [原始输出](extract-rootfs.log) 和 [退出状态](extract-status.txt)。

```text
Enter password (will not be echoed):ERROR: Wrong password : rootfs.rw.ext4.bin.raw
```

## 2. 指定工具的预检

先查看 [emu_boot_probe.py 帮助](probe-help.txt) 和源码。由于无法取得真实 rootfs，预检只将 `update/ISP/Bin/` 原样复制到 `_work/partial-isp/bin/` 供架构识别。在 `~/IotAgentQemu` 中用指定 Python 运行了 `--rootfs .../_work/partial-isp --probe "GET /" --json .../out/boot.json`。

[boot.log](boot.log) 显示 `arch=aarch64`、`supported_by_substrate=false`、`outcome=UnsupportedArch`，退出码 1。该工具仅声明支持 mipsel、mipseb、armel、armhf，在选择内核或发出 HTTP 请求前就退出，因此没有 host_port、readiness 或响应。空的 web_daemon 字段仅针对这一小组文件。脚本提前返回时没有写入 --json 文件，[boot.json](boot.json) 逐字节复制自其 JSON 标准输出，详见 [boot-status.txt](boot-status.txt)。

## 3. 手工全系统仿真

使用 QEMU 10.2.1 的 `qemu-system-aarch64`、virt、Cortex-A57、TCG、单核和 1024 MiB 内存。清华 Ubuntu Ports 镜像提供了 Linux 5.4.0-216-generic、BusyBox、glibc 和兼容库。通过本机 Ubuntu 归档公钥验证 InRelease，再核对索引与包的 SHA-256。只在临时目录解出文件，未向宿主安装软件。见 [下载和验签](packages.log)、[包清单](packages.sha256) 与 [内核配置和镜像摘要](initramfs.log)。

自建 initramfs 的 `/init` 挂载 proc、sysfs、devtmpfs，加载 virtio 模块，配置来宾网络。QEMU 把外层解出的原始 TAR 作为只读 `/dev/vda` 暴露给来宾，未共享宿主目录。来宾确认 `ro=1`，在内存中解开 TAR。四个升级程序的散列与宿主解包结果相同，动态加载器 `--list` 对四者均返回 0。仅执行了样本中 `7za` 的列表功能，7 个归档均返回 0。未执行升级、重启或停看门狗程序，未刷写。通用内核和自建 init 无法验证设备驱动、厂商启动脚本和实际升级行为。

| 运行 | 服务器时间（2026-12-29） | PID | 结果 |
| --- | --- | ---: | --- |
| [首次](attempt1/console.log) | 02:27:31–02:27:52 | 1980109 | 读取样本成功。BusyBox 报 `netstat: invalid option -- 'p'`，原始记录保存在 attempt1/。转发端口 54629，curl 退出 56。 |
| [最终](console.log) | 02:28:28–02:28:49 | 2517709 | 改用 `netstat -lntu` 返回 0。约 9.26 秒到达诊断脚本的探测点。来宾主动关机，QEMU 退出 0。 |

[完整串口及内核日志](console.log) 中第 234 行进入诊断 init，第 255 行检查只读介质，第 295 行开始核对动态库，第 325 行开始列出内部归档，第 550 行起为进程、网络和关机记录。启动命令、时间及 curl 命令见 [qemu-run.log](qemu-run.log)。[qemu.json](qemu.json) 中 guest_ready 表示诊断脚本已就绪，firmware_booted 为 false。

## 4. 监听与 HTTP

- 来宾接口为 `lo` 和 `eth0`，IPv4 地址分别为 `127.0.0.1/8` 和 `10.0.2.15/24`。未启动替代 Web 服务。来宾 [netstat -lntu](netstat.txt) 只有表头，串口中的 /proc/net/tcp、tcp6、udp、udp6 也都没有套接字记录。
- QEMU 用户网络使用 `restrict=on`，仅转发 `127.0.0.1:40981 → 10.0.2.15:80/TCP`。[宿主 ss](host-ss.txt) 确认 IPv4 回环监听者为本次 QEMU。80 是测试选择的目标端口，未观察到来宾监听。
- 从服务器回环地址向本次转发端口发送 `GET / HTTP/1.1`，Host 为 `192.168.0.1`。curl 建立连接并发出请求后报 `Recv failure: Connection reset by peer`，退出 56。未收到 HTTP 状态行、响应头或正文。见 [原始 curl 输出](probes.txt)。没有可确认的 Web 路由或升级接口。

## 5. 复现、清理与继续条件

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B07-23/out/commands.sh'
```

[commands.sh](commands.sh) 含解包、工具预检、来宾 init、QEMU 与 curl、结果核验及退出清理。重跑会联网读取清华 Ubuntu Ports 镜像，在 `out/replay-日期时间-PID/` 留下新日志。需要同一版本的包仍在源中。若已有 `_work`，脚本会停止以免覆盖。虚拟机启动前检查已有 QEMU 作业，端口动态分配。

[核验结果](checks.txt) 和 [清理日志](cleanup.log) 显示本任务的两次虚拟机均已退出，`_work/` 已删除，样本校验通过。第二次结束时 `pgrep -a qemu-system` 还有其它作业的 qemu-system-arm，未操作该进程。

继续验证厂商 Web 和升级流程需要同版本已授权解包的 rootfs、appfs，最好同时提供 ramdisk、内核、设备树或厂商正式的解包工具。现有记录只能确认升级包中明文工具的 AArch64 运行环境和镜像封装。

