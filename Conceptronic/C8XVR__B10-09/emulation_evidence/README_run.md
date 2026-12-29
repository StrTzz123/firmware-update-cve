# B10-09 固件全系统仿真记录

2026-12-28 UTC · Tsinghua · `~/lab_runs/B10-09/`

**两套原厂用户空间都启动到了 BusyBox 控制台，设备应用未启动。** 两套原厂内核在测试机型上都没有串口输出。换用 Debian ARM 内核后，原厂 init、udevd、串口 shell 和来宾网卡可用。两次采样都没有 TCP/UDP 监听，HTTP 请求均被重置。当前结果不能用于验证 Web 页面或升级流程。此次只请求了 `GET /`，没有提交升级。

| 观察项 | 第 1 套 · virt1 | 第 2 套 · virt2 |
| --- | --- | --- |
| 原厂内核 / BusyBox | 3.10.0 / 1.20.2 | 3.0.8 / 1.16.1 |
| 原厂 BusyBox 的 ARM 属性 | Cortex-A7、ARMv7 | Cortex-A9、ARMv7 |
| 启动时间 UTC | 20:34:51 | 20:35:28 |
| 来宾控制台 | root@dvrdvs | guest@dvrdvs |
| 失败点 | 原厂 ded 打不开 hikded，未生成 /home/start.sh | rcS 直接执行 /home/hik/start.sh，出现语法错误 |
| 本次临时回环转发 | 127.0.0.1:48041 → 10.0.2.15:80 | 127.0.0.1:43415 → 10.0.2.15:80 |
| curl 结果 | 退出码 56，无 HTTP 状态行 | 退出码 56，无 HTTP 状态行 |
| 最后一次采样时的来宾 uptime | 26.69 s | 26.05 s |

## 解包和架构

样本 `sample.fw` 大小 29,568,937 字节。运行前后 SHA-256 均为 `10e6651190e56ee5a5987abefbd8f7d0c601916e1b94dbecc6107bbf2dce8bba`。解包和镜像构建都在远端 `_work/` 进行。

1. 7z 从 ZIP 提取 `digicap.dav`。binwalk 找到两段小端 CramFS。按精确位置截取后，分别用 7z 解出 8 个文件。每套都包含 `uImage`、`start.sh`、`sys_app.tar.lzma`、`webs.tar.lzma`、`gui_res.tar.lzma`、`new_10.bin`、`WebComponents.exe` 和 `player.zip`。
2. 两个 uImage 都内含 ARM zImage。分别从下表中的 LZMA 流解压出内核 Image。按 newc 记录逐项解析至 TRAILER!!!，得到 rootfs1、rootfs2 和保留原始设备节点信息的两份 CPIO。偏移按字节计，从 0 开始，区间右端不含。以实际 CPIO 记录为准，单纯查找 070701 或 TRAILER!!! 也会匹配到内核字符串。

| 套件 | CramFS 在 DAV 内的起点 / 长度 | LZMA 在 uImage 内的起点 | CPIO 在 Image 内的区间 | 条目数，含根目录 |
| --- | --- | --- | --- | --- |
| 1 | 108 / 14,995,456 | 8,088 | [5,277,236, 8,842,004) | 172 |
| 2 | 14,996,076 / 14,573,568 | 10,716 | [123,056, 3,182,436) | 157 |

3. 两套 `/init → sbin/init → ../bin/busybox`。BusyBox、ded、udevd 都是 32 位小端 ARM EABI5，动态解释器为 `/lib/ld-uClibc.so.0`。两套 uClibc 分别为 0.9.33.2 和 0.9.32.1。详见 [文件列表和 ELF 头](layout.txt)、[内核 1 扫描](Image1.scan)、[内核 2 扫描](Image2.scan) 和 [解包日志](extract.log)。
4. 两套的三种外层 .tar.lzma 均未通过标准 LZMA 测试，原文为 `File format not recognized`，见 [archive-tests.log](archive-tests.log)。文件名和 file 的签名匹配不足以确定内容格式。未取得独立的设备业务主程序或 Web 进程可执行文件，故没有这类程序的 ELF 头。Windows 播放组件只做了文件识别和列表检查。

## 启动过程

### 指定探测工具

按要求进入 `~/IotAgentQemu`，依次对两份根文件系统执行 `emu_boot_probe.py --rootfs … --probe "GET /" --json …`。两次都识别出 armel、uClibc、bus_mode=none、supported_by_substrate=true，web_daemon 为空，outcome=NoWebDaemon，退出码 1。工具在创建 VM 之前就返回了，没有 host_port、readiness 或 probes。这个结果只描述工具识别到的基础 rootfs。

工具在这个分支只向标准输出打印 JSON。保留了 [boot.log](boot.log) 和 [boot2.log](boot2.log)，逐字节复制为 [boot.json](boot.json) 和 [boot2.json](boot2.json)。退出码及复制说明见各自的 .status 文件。后续手工全系统仿真的动态端口仅记录在各自的 run.json。

### 原厂内核

QEMU 10.2.1 的 [ARM 机型清单](arm-machines.txt) 不含对应的海思机型。第一套内核中可见 HI3521A 标识。以 `vexpress-a15`、Cortex-A15、单核 TCG、512 MiB、无网络和 ttyAMA0 测试。首次音频配置报 `qemu-system-arm: no default audio driver available`，原文保存在 initial-audio/ 下。改用 `-audio none` 后，两份原始 uImage 各运行 15 秒。另将 uImage 的 64 字节头剥离，原始 zImage 各运行 12 秒并启用 QEMU 的 unimp、guest_errors 日志。

四次都没有串口字节，zImage 也没有输出设备诊断。到观察时限后由脚本终止 QEMU。各目录中的 run.txt 记录完整命令、PID、时长和退出状态，qemu.log 是 QEMU 输出，console.log 为零字节。见 [native1](native1/run.txt)、[native2](native2/run.txt)、[zimage1](zimage1/run.txt)、[zimage2](zimage2/run.txt)。板型和串口映射不匹配是可能原因。日志无法判断原厂内核具体执行到了哪一步。

### 通用 ARM 内核与原厂用户空间

换用 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，机器选 `virt,highmem=off`，Cortex-A15、单核 TCG、512 MiB。使用 `qemu-system-arm` 全系统虚拟机。参数和启动时间见 [virt1/run.json](virt1/run.json) 和 [virt2/run.json](virt2/run.json)。版本、内核配置和模块摘要见 [environment.txt](environment.txt)。

- [initrd.py](initrd.py) 将附加 CPIO 接到每份原始 initramfs 后面，添加 /lab 下的启动、观察脚本和配套模块，把对应 CramFS 的 8 个文件预放到 /home/hik。通用内核配置为 `# CONFIG_CRAMFS is not set`，来宾也没有原设备的 MTD 分区。预放文件能让后续脚本读取内容，未模拟真实闪存挂载。
- [early.sh](early.sh) 加载 virtio_mmio、failover、net_failover、virtio_net、virtio-rng，配置 eth0 后运行 [observe.sh](observe.sh)，并以 exec 将 PID 1 交给原厂 /sbin/init。原厂 inittab、rcS 和可执行文件未修改。观察脚本采集 PID 1、挂载点、进程、设备、网卡和套接字。
- **第 1 套**的 [S90start_cramfs](rootfs1-startup.txt) 依赖 /proc/hkvs/ability 提供 BOOTMODE。默认启动时该路径缺失，脚本提前返回。采集首次启动状态后，观察脚本只为额外一次原厂 S90start_cramfs 调用指定 `BOOTMODE=cramfs`，并开启 shell 跟踪。挂载失败后，原厂 ded 仍从已预放的路径尝试加载脚本。外层脚本返回 0，后续后台启动实际失败。见 [串口 1](virt1/console.log) 第 214–226、356–378 行。

```text
mount: mounting /dev/mtdblock1 on /home/hik failed: No such device
+ /bin/ded -d /home/hik/start.sh /home/start.sh
Open hikded fail. errno[2]
S90start_cramfs shell rc=0
+ /home/start.sh
/etc/rcS.d/S90start_cramfs: line 1: /home/start.sh: not found
```

- **第 2 套**的 [rcS](rootfs2-startup.txt) 以 /dev/hikded 是否存在选择启动路径。通用内核没有该设备，rcS 直接执行 /home/hik/start.sh。shell 无法解析其内容，随后进入 guest 控制台。见 [串口 2](virt2/console.log) 第 214–241、369–375 行。原始日志保留了不可打印字节。

```text
mount: mounting /dev/mtdblock1 on /home/hik failed: No such device
/home/hik/start.sh: line 1: syntax error: unexpected "("
ls: /dev/hikded: No such file or directory
```

两次都未看到 /home/start.sh 生成，/home/app 为空。当前阻塞点是原厂应用装载所需的板级设备和启动环境。继续验证完整应用需要兼容的原厂平台环境，或厂商可直接运行的测试版应用和 Web 资源。

## 网络与 HTTP 证据

来宾有 lo 127.0.0.1 和 eth0 10.0.2.15/24。仅使用 QEMU 用户态网络，设置 `restrict=on,ipv6=off`，转发绑定到服务器的 127.0.0.1。服务器 `ss -ltnp` 显示监听者是相应 QEMU PID。来宾 `netstat -lntu` 返回 0，只有表头，`netstat -an` 和 /proc/net/{tcp,tcp6,udp,udp6} 也没有 IP 套接字记录。可见 udevd 的本地 UNIX 数据报套接字 `@/org/kernel/udev/udevd`。末次进程和 netstat 快照仍无网络服务。

curl 禁用代理，向临时转发端口发送 HTTP/1.1 `GET /`，使用与小工具一致的 `Host: 192.168.0.1`。两次均连接到本地转发端口并发出请求，得到 `curl: (56) Recv failure: Connection reset by peer`，未收到 HTTP 状态行、响应头或正文。没有确认可访问的 Web 或升级接口。未启动代替固件的 HTTP 服务。

| 原始记录 | 第 1 套 | 第 2 套 |
| --- | --- | --- |
| 串口、内核、进程和接口 | [console.log](virt1/console.log) | [console.log](virt2/console.log) |
| 来宾网络原始片段 | [netstat.txt](virt1/netstat.txt) | [netstat.txt](virt2/netstat.txt) |
| 服务器端口归属 | [ss-host.txt](virt1/ss-host.txt) | [ss-host.txt](virt2/ss-host.txt) |
| curl 合并输出 | [probes.txt](virt1/probes.txt) | [probes.txt](virt2/probes.txt) |

out 顶层同名的四份文件均是第 1 套的逐字节副本。两套实际命令和 curl 退出码保存在各自的 run.json。串口保留 CRLF 和控制字符。

## 复现与清理

从本机通过指定 SSH 别名执行下列命令。完整复跑按顺序启动各台 VM，使用动态回环端口，结果另存于 out/replay.*，不覆盖本次记录。脚本检查样本摘要，若已有 _work 则退出以免覆盖。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-09/out/commands.sh'
```

[commands.sh](commands.sh) 调用同目录的辅助文件。加 `--prepare-only` 可只重建镜像。本次已用此选项独立复核，[重建日志](rebuild.log) 和 [重建摘要](replay.Nbm3HMDR/initramfs.sha256) 可查。两份原始 CPIO 和两份扩展 CPIO 的 SHA-256 全部与 [首次构建](initramfs.sha256) 一致。

每次仅运行一台本任务的 VM，进程由启动脚本按 PID 结束并等待退出。日志中的 `terminating on signal 15` 来自脚本限时或采样完成后的清理。已执行 `pgrep -a qemu-system`，见 [运行前](pgrep.before.txt) 和 [结束后](pgrep.after.txt)。服务器还有其他任务的 QEMU，未对它们操作。此次没有遗留 VM、临时端口或 _work。详见 [校验记录](verification.txt) 与 [样本检查](sample.check)。

