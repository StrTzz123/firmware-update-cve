# B07-05 固件全系统仿真记录

**仅部分启动。** QEMU 的 ARM Linux 已执行到用户空间，原厂 `/app/etc/rc.local` 能运行。在补充运行库的环境中，原厂 `spk` 记录了 SPIP-V3.5.0 版本，随即在 Flash 初始化阶段退出。没有观察到原厂 TCP 或 UDP 监听，也没有收到原厂 Web 响应。升级功能未调用，无法据此判断升级兼容性。

**可重复的正向结果**来自单独的静态文件对照。BusyBox 能通过 HTTP 完整返回样本中的首页。此对照没有运行原厂服务，不能证明登录、动态接口、页面交互或升级可用。

所有操作经 `ssh -o BatchMode=yes Tsinghua` 在服务器的 `~/lab_runs/B07-05/` 下完成。本次解包始于服务器时间 2026-12-29 02:14（UTC+8），清理核验于 02:21 完成。来宾时钟使用 UTC。以下相对路径以 `out/` 为起点。

## 运行结果与转发

每行是独立启动的一台虚拟机，前一台关机后才启动下一台。表中端口属于当时的服务器回环地址 `127.0.0.1`，均已关闭。来宾通过 `eth0` 使用 `192.168.0.1/24`，另有 `lo`。宿主转发端口由 QEMU 监听，判断固件服务是否可用以客机内的监听快照和实际响应为准。

| 轮次与日志目录 | 服务器端口 → 客机 TCP 80 / 443 | 客机内观察 | GET / 与 TLS |
|---|---|---|---|
| 无补充运行库，`control/` | 56505 → 80，42181 → 443 | 缺动态加载器，`spk` 未执行，无 IP 监听 | HTTP 连接重置，TLS 失败 |
| **原厂脚本主轮次，当前目录** | **52135 → 80，59053 → 443** | `spk` 打开 Flash 失败，仅见 `haveged` 的 Unix 套接字 | curl 退出 56 / 35，响应均为 0 字节 |
| 临时块设备，`storage/` | 35139 → 80，41229 → 443 | `spk` 可打开设备，控制调用失败，无 IP 监听 | curl 退出 56 / 35，响应均为 0 字节 |
| 仅静态首页对照，`ui-only/` | 59951 → 80，34489 → 443 | 实验用 BusyBox httpd 监听 `192.168.0.1:80` | HTTP 200，TLS 失败 |

主轮次的 `netstat.txt` 在早、中、晚三次采样中都只显示 `@/sys/entropy/haveged` 处于 Unix 域监听状态。没有发现可供调用的原厂 HTTP、HTTPS 或升级接口。`probes.txt` 保存了请求及 curl 原文，其中 HTTP 为 `curl: (56) Recv failure: Connection reset by peer`，HTTPS 为 `curl: (35) Send failure: Broken pipe`。TLS 握手未完成，未传送 HTTPS 应用请求。

## 样本和自动工具

- 样本 SHA-256 为 `03296859ac2deed86a54839b07d0c27137ea147280c0b6e0d08bc88ef64a1511`。运行前后相同。
- ZIP 内仅有一个 `SPIP-V3.5.0-ST1-20260129-app.bin` 文件。DVFW 头标识 `app`，binwalk 在文件偏移 60（0x3c）检出小端 JFFS2，载荷长 3,964,160 字节。按头部长度截取后用 Jefferson 解包到 `_work/replay/rootfs`，得到 80 个普通文件、19 个子目录和 1 个符号链接。解包清单、ELF 头、依赖、启动脚本和驱动版本见 `layout.txt`、`extract.log`。
- 该树对应设备上的 `/app` 分区。样本未提供原机内核、基础系统的 init、动态加载器或完整 Flash 布局。`bin/spk` 为 32 位小端 ARM EABI5、soft-float、ARMv6KZ，解释器为 `/lib/ld-uClibc.so.0`。`bin/fwupgrade` 同为 ARM EABI5 soft-float。
- 先阅读了 `emu_boot_probe.py` 并记录 `--help`。在 `~/IotAgentQemu` 下用指定 Python、原始解包目录和 `--probe "GET /"` 执行。返回 `arch=armel`、`supported_by_substrate=true`、`web_daemon=""`、`outcome=NoWebDaemon`，退出码 1。工具在创建 VM 前返回，未生成 `host_port` 或响应，也未执行其末尾的 JSON 写入。已核验标准输出是合法 JSON，并从 `boot.log` 原样复制为 `boot.json`。另见 `boot.exit`、`boot-source.txt` 和 `boot-help.txt`。

## 启动方法和阻塞点

1. 使用 QEMU 10.2.1 的 `qemu-system-arm`，`virt` 机型、Cortex-A15、TCG、1 核、256 MiB。加载服务器上已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和配套 virtio 模块。以 BusyBox 和自建 `/init` 组成内存根文件系统，样本树复制到 `/app`。为 `/data`、`/app/flash` 提供临时 tmpfs。串口为 ttyAMA0。QEMU user 网络使用 `restrict=on`，仅将本机回环 TCP 端口转发到客机。具体命令见每轮的 `qemu.cmd`。
2. 在无补充运行库的对照中，`control/console.log` 第 207 和 261 行分别记录 `/lib/ld-uClibc.so.0: No such file or directory` 和 `/app/bin/spk: not found`。可执行文件本身存在。
3. 主轮次复用任务目录原有的 Debian armel 软件包和 `compat.c` 源码，重新编译小型 libc 兼容库，提供启动、字符表和部分标准 I/O 符号。此兼容方案无法保证完整的 uClibc ABI 行为。未修改 `spk`、原厂启动脚本或升级程序。客机记录的 `spk` 哈希与解包文件一致。
4. `console.log` 第 186 行进入 `/init`，第 230 行开始执行原厂脚本。GPIO 43 无效。`vmm.ko`、`xbus_rpc.ko`、`media_process.ko` 的版本为 4.9.129 ARMv6，与所用 6.1.0-50-armmp ARMv7 内核不匹配，均报 `invalid module format`。对 `/dev/mtdblock4`、`/dev/mtdblock8` 的 JFFS2 挂载均报 `No such device`。脚本仍完成 Web 文件复制，随后运行 `spk`。
5. `console.log` 第 280 行显示 `[ERR]: FLASH check failed!`。第 409–412 行保留了程序启动版本日志。第 417、446、448 行的系统调用表明 `execve("/app/bin/spk", ...)` 成功，`openat(AT_FDCWD, "/dev/flash0", O_RDWR)` 返回 `ENOENT`，随后 `exit_group(0)`。未看到该进程调用 `bind` 或 `listen`。退出码为 0 不能用来判断应用就绪。
6. `storage/` 轮次额外创建一个 16 MiB 的临时磁盘，大小是仿真假设。按 DVFW 头中的 0x800000 字段放入 JFFS2 载荷，其余置为 0xff。将客机 `/dev/flash0` 链接到 `/dev/vda`，并复制样本自带的默认数据库到来宾 `/data`。`storage/console.log` 第 449–451 行显示设备已打开，两次 ioctl 均返回 `ENOTTY (Inappropriate ioctl for device)`，同样出现 Flash 错误。磁盘前后哈希一致。通用块设备无法提供这里所需的板级驱动行为。调用名称以 strace 的解码为准，未据此推定厂商私有操作的含义。
7. 如需继续原厂流程，最有用的补充材料是同型号匹配的基础系统、原机内核和板级设备支持，尤其是 Flash 驱动、分区映像及对应的设备模型。现有 QEMU 机型表见 `arm-machines.txt`，未见 FH8852 机型。即使补齐运行库，仍需解决 Flash、GPIO 和媒体驱动差异。

## 静态首页对照

单独启动的虚拟机只运行 `/bin/busybox httpd -f -p 192.168.0.1:80 -h /app/web/www` 提供静态资源。没有启动原厂脚本。服务器请求 `http://127.0.0.1:59951/`，收到 `HTTP/1.1 200 OK`。含响应头共 146,392 字节，正文 146,176 字节，逐字节等于 `web/www/index.html`。两者 SHA-256 均为 `ca1e7145d5268aef345dd391c21d6977174dca0a74c4b169eaed4b086637c6fc`。见 `ui-only/http.raw` 和 `ui-only/comparison.json`。这也验证了相同网络配置下 QEMU 端口转发可以传输页面。

## 文件与复现

- `summary.json` 汇总四轮 PID、起始时间、端口、监听、curl 结果及关机状态。`result.json` 的 `power_down` 和 `qemu_exit` 描述虚拟机关机结果。`probe_window` 只表示到达采样时间。
- 每轮的 `console.log` 是原始串口输出，包含内核、进程、接口和套接字快照。`netstat.txt` 摘录原始套接字段，`host-ss.txt` 记录宿主 QEMU 转发器。`spk.strace` 从有兼容库的两轮串口日志中提取，记录选定的进程、文件、设备和监听调用。
- `http.raw` 和 `https.raw` 保存 curl 的含响应头标准输出，`*.trace` 保存标准错误。`probes.txt` 汇集命令、输出和退出码。无响应时 raw 文件为零字节。`qemu.log` 是 QEMU 自身标准输出和错误，可能为空。
- `support/` 保存重建脚本、兼容库源码和从本任务原有缓存保留的 5 个 armel 软件包。`build.log` 记录版本和校验值。各轮 `initrd.sha256` 对应当时的临时镜像，重建时文件时间和动态端口可能变化。
- 本次最初两轮使用的 BusyBox 不支持 `netstat -p`，原始记录保存在 `instrumentation/`。改为 `netstat -lntu`、`netstat -lx` 和 `/proc/net` 后重新运行，本文采用修正后的四轮。任务开始时已存在的同名报告备份在 `previous-files/`。原有 `first-try/`、`baseline/`、`uclibc/`、`compat/`、`trace/`、`blank/` 等历史记录没有纳入本次结论。
- 全程按任务串行启动，所有本次虚拟机均已关机。已删除 `_work/`，通过 `pgrep -a qemu-system` 核对无本任务残留，未干预其他任务的进程。见 `cleanup.txt`。

从本机执行下列命令可顺序重建最终四轮。脚本使用同一台服务器上的工具和内核，将新结果放入 `out/replay-时间戳-PID/`，保留本次报告。它会拒绝覆盖已有的 `_work`，退出时清理自己创建的临时目录。

```sh
ssh -o BatchMode=yes Tsinghua 'bash "$HOME/lab_runs/B07-05/out/commands.sh"'
```
