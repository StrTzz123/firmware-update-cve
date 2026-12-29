# B04-10 固件全系统仿真记录

2026-12-28，在 Tsinghua 远程 Linux 上运行，工作目录为 `~/lab_runs/B04-10/`。主机运行时间按 UTC 记录。串口内的固件应用时间可能为 UTC+8。

**部分启动。** 原厂 3.4.35 内核在 QEMU virt 上未见串口输出。换用 6.1.0-50-armmp 内核后，原厂 BusyBox init、rcS、网络和串口登录提示均出现。自动启动止于无电子标签的 DHCP 分支。手动启动中间件并提供测试配置后，GPIO 打开失败，主程序 `mwareserver` 退出。未收到 HTTP 状态行，无法验证 Web 页面或升级流程。

## 样本和文件系统

- ZIP 外层版本为 `IPC_G6102-B5025P22D1907C63L01`，内部版本为 `GIPCV600R001B02D025SP22C63L01`。SHA-256 为 `7e783417f4bfe4378cf8aa1d2dd62820cbf788fd87ba597e210728f6374b1923`。
- `uimage.bin` 是 64 字节 uImage 头加 ARM zImage，载荷 CRC32 已核对。自文件偏移 16403 解开 gzip，得到内核 Image。取其半开区间 [4403772, 14268264) 得到 newc initramfs。宿主解包时跳过设备节点 `dev/console`，来宾直接使用原始归档，保留该节点。
- `program.bin` 为 UBI，PEB 131072、LEB 126976，序号 708747427，唯一应用卷 `program`。通过 ubireader 恢复文件和原始 rwx 位，保留软链接，不在宿主修改属主。合入 `/program`，`/www` 指向 `program/www`。合并树有 1160 个普通文件，不含实验脚本及单独解开的 `customize.zip`。后者为定制资源，本次未执行安装。未执行 U-Boot 或写入闪存。
- `bin/busybox`、`program/bin/mwareserver`、`maintain`、`cfgtool`、`update_move`、`www/cgi-bin/main.cgi` 等为 32 位小端 ARM ELF、EABI5、soft-float、glibc，解释器为 `/lib/ld-linux.so.3`。各自的 CPU 属性和库依赖见 [layout.txt](layout.txt)。[package.txt](package.txt)、[scan.txt](scan.txt)、[kernel-scan.txt](kernel-scan.txt)、[initramfs.list](initramfs.list) 和 [ubi.txt](ubi.txt) 保留包和分区证据。

## 启动次序和观察

先阅读 `emu_boot_probe.py`，在 `~/IotAgentQemu` 用指定解释器对合并树运行 `--probe "GET /"`。结果为 `armel`、`glibc`、`bus_mode=none`、`web_daemon=""`、`NoWebDaemon`，退出码 1。该分支在启动虚拟机和写 JSON 前返回，没有 host_port 或探测结果。[boot.log](boot.log) 原样复制为 [boot.json](boot.json)，详见 [boot.status](boot.status)。后续 QEMU 端口独立记录。

| 轮次与证据 | 来宾运行情况 | 主机回环端口对应来宾 80 / 443 |
|---|---|---|
| [原厂 zImage](vendor.status) | virt、Cortex-A15、单核、无网卡，20 秒超时，退出码 124，vendor-console.log 为 0 字节。vendor-qemu.log 有超时终止消息。串口无输出不足以判定具体停在何处。 | 无 |
| [01-early](01-early/console.log) | 换用通用 ARM 内核。首次引导缺 /dev/null，exec /init 返回 Permission denied，PID 1 退出并触发 panic。尚未探测。 | 48747 / 34247 |
| [基础启动](console.log) | 预建 /dev/null，直接执行固件的 /bin/busybox init。跑到 S40network、串口登录和 udhcpc。三次均只有 telnetd 监听 TCP 23。 | 35129 / 53779 |
| [02-middleware](02-middleware/console.log) | 在基础启动后手动执行原厂 mware_init.sh。动态加载器返回 127，cfgtool、mwareserver、maintain 都找不到 libsns.so。仍只有 TCP 23。 | 34649 / 58477 |
| [03-sensor](03-sensor/console.log) | 按 init.sh 的 GZ_TEST 分支设置来宾 /tmp/libsns.so 指向固件 libsns_imx290.so。加载器返回 0，cfgtool 选用 UNIPC-C 出厂配置。中、末次见 daemon 和 maintain，新增 UDP 7788，mwareserver 未驻留。 | 55423 / 36089 |
| [04-profile](04-profile/console.log) | S41lab 在内存中提供 UNIPC-C 通用配置、模拟的型号缓存和板型、传感器文本。仍进入 DHCP 分支。手动执行中间件后，另行直接启动 mwareserver，退出码 1。 | 42789 / 54511 |
| [05-driver-logs](05-driver-logs/console.log) | 增加通用板名、CPU 文本和 syslogd，采集驱动与中间件报错。状态始终未完成，直接重试仍退出 1。TCP 23、UDP 7788。 | 37591 / 57047 |

这些测试配置只存在于来宾的内存文件系统。UNIPC-C 是包内回退配置，IMX290 是脚本支持的测试选项，均未确认为样本实机配置。后两轮中手动执行中间件和重试主程序只在没有相应进程时进行，详见各自的 `S41lab` 和 `observe.sh`。没有修改样本或固件 ELF。

## 失败点与证据

1. 基础启动使用 QEMU 10.2.1、TCG、virt、Cortex-A15、双核、512 MiB 和服务器的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。匹配的 virtio_mmio、failover、net_failover、virtio_net 均加载成功。启动的根文件系统是原厂 cpio 加解包后的应用卷与实验脚本。没有实际 NAND、板级 GPIO 或摄像头。原厂 kgpio.ko 的 vermagic 为 3.4.35，与运行内核不匹配。详细环境见 [environment.txt](environment.txt) 和 [boot-path.txt](boot-path.txt)。
2. 最初的驱动和分区异常包括 `ubimkvol: error!: UBI is not present in the system`、`mount: mounting ubi0:program on /program failed: No such device` 以及缺失 `/proc/driver/producttype`。应用文件已预置在 /program，实际挂载失败后仍能运行。config、calibration、cfgbak 没有实机持久化数据。
3. `/program/bin/init.sh` 第 51–75 行从 manuinfotool 输出取 PROTOTYPE_NAME。02 轮的 /tmp/manuinfo 为 0 字节。05 轮单独 get 可以读到测试值，但原脚本使用的管道结果仍为空。故先准备 /tmp/bin/update，再启动 udhcpc 并 exit 1，未到第 501 行启动 mware_init.sh。可查基础 console.log 第 330–340 行与 05 轮的 prototype 输出。准备升级工具不代表升级服务可用。
4. 补齐传感器库后，[最后一轮串口](05-driver-logs/console.log) 第 453 行显示 `ls: /dev/gpioDev: No such file or directory`，第 709 行显示手动重试退出码 1。第 728–751 行的应用日志依次报告 `Open gpio device fail`、`GpioOpenFd fail.`、`CheckGpioFd fail!`、`GetProductAllInfo fail`、`ProductInfoInit fail!`、`DRV_Load Base fail`。这是已确认的应用初始化阻塞点。状态文件仍为 `state: [0]`。相关串口片段见 [driver-errors.txt](driver-errors.txt)。尚无法判断补齐 GPIO 后是否还有其他硬件依赖。

## 网络、探测与复查

- 采用受限用户态网络 `restrict=on`，主机只在 127.0.0.1 转发 HTTP 和 HTTPS。来宾 eth0 为 192.168.0.13/24，默认网关 192.168.0.1，lo 为 127.0.0.1。来宾报告 `:::23` 的 telnetd，以及部分对照轮次 `0.0.0.0:7788` 的 maintain。两者都没有做主机转发或协议交互。
- 配置文件声明 80 和 443，静态树包含 /www/index.htm 和 /www/cgi-bin/main.cgi。五轮有效启动的 15 组来宾快照均未见这两个端口监听。宿主 ss 记录的是 QEMU 转发套接字。每轮中、末期各做一次 HTTP 和 HTTPS 根路径测试，总共 20 次。HTTP GET / 均为 `curl: (56) Recv failure: Connection reset by peer`，HTTPS 在 TLS 握手时失败，curl 退出码 35，未送出 HTTP 请求。所有 stdout 为 0 字节。没有验证可用 Web / CGI 或升级接口，也没有提交升级。
- 根目录下的 [console.log](console.log)、[netstat.txt](netstat.txt)、[host-ss.txt](host-ss.txt) 和 [probes.txt](probes.txt) 对应基础启动。各子目录同名文件对应各自实验。console.log 是串口原始字节，netstat.txt 是包含 netstat 和 /proc/net 的原始片段。probes.txt 汇集命令和输出，另有逐次保存的 *.stdout 与 *.stderr。qemu.cmd 为真实命令，qemu.log 为 QEMU 进程输出，run.json 记录时间、PID、回收状态和 curl 退出码。QEMU 正常被采集器终止时日志中会出现 signal 15。完整汇总见 [results.json](results.json)。
- [commands.sh](commands.sh) 整理了解包、工具调用、全系统启动和清理步骤，依赖本目录中的 [run_vm.py](run_vm.py)、[summarize.py](summarize.py) 及各轮脚本。通过 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-10/out/commands.sh'` 可重跑，输出另存 out/replay-*，端口动态选取。原始步骤已按轮次执行，整理后的脚本通过语法检查，未重复整批运行。
- 所有来宾都按顺序运行。检查结果见 [verification.txt](verification.txt)、[pgrep.after](pgrep.after)、[hash-after.txt](hash-after.txt) 和 [cleanup.txt](cleanup.txt)。pgrep 对其他任务仅保留 PID 和程序名。未终止其他任务。测试结束已删除 _work，所有上述转发均已关闭。
