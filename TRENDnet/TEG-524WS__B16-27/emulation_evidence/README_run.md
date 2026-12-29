# B16-27 固件全系统仿真记录

2026-12-28，Tsinghua 远程 Linux x86_64。时间以 `runs.tsv` 的 UTC 为准。所有路径相对于 `~/lab_runs/B16-27/out/`。

## 结论

**两个明文版本都能用替代内核运行原厂 BusyBox、启动脚本和串口 Shell。交换机管理程序在读取板卡标识时退出，Web 界面和升级流程均未就绪。** 两个版本的原厂内核也分别做了两种加载测试，均未观察到用户空间启动。3.01.012 的载荷有 AES Crypt 封装标记，未解密、未运行。没有进行升级、写闪存或提交表单。

| 版本 | 主运行证据目录 | QEMU 运行时长 | 服务器回环转发到来宾 TCP 80 | 来宾 TCP/UDP 监听 | GET / |
|---|---|---:|---|---|---|
| 2.10.024 | 本目录 | 72 秒 | 127.0.0.1:49057 → 192.168.1.1:80 | 5 次采样均未发现 | 3 次重置，均 0 字节 |
| 1.10.026 | `v1/` | 42 秒 | 127.0.0.1:41097 → 192.168.1.1:80 | 4 次采样均未发现 | 2 次重置，均 0 字节 |

上述端口已经关闭。它们是 QEMU 在服务器上的临时监听。来宾接口为 `eth0 192.168.1.1/24` 和 `lo 127.0.0.1/8`。观察到了 `ttyS0` 的本地 Shell，没有发现可通过网络访问的服务。只探测了 HTTP 根路径。文件系统里存在 `/var/www/iss/fw_upgrade.html` 和 `fw_upgrade_view.js`，仅证明有前端资源，无法据此认定任何在线升级接口可用。

## 样本与解包

原始 `sample.fw` 是 34,760,921 字节的 ZIP，含 3 个二进制 .hex 镜像、升级说明 PDF 和发行说明。SHA-256 为 `853be9ca9b1dff90439368608c7f60490e2e7f9b4021ebd9dd2d14d37c8129f1`，首尾一致。随包发行说明把 1.10.026 和 2.10.024 列为从 1.00.010 升级时依次加载的版本。本次分别独立冷启动，选择可解包的较新版本为主测对象。

| 镜像 | gzip 内核偏移 | SquashFS 偏移 | SquashFS 字节 | 原始条目数 |
|---|---:|---:|---:|---:|
| TRENDNET-2-10-024-FW.hex | 128 | 936416 | 11160864 | 1192 |
| TEG-524WS-1-10-026-ALL.hex | 345552 | 1281744 | 9405724 | 902 |
| TRENDNET-3-01-012-FW.hex | 未提取 | 未提取 | — | — |

- `layout.txt` 包含 ZIP 清单、分镜像校验值、发行说明节选、头部字节、binwalk 结果、启动脚本、ELF 头和两份完整文件列表。3.01.012 在偏移 0x40 可见 `AES 02` 和 `aescrypt 3.13`，此次扫描未识别明文根文件系统。
- 两个根文件系统均为大端 SquashFS 3.1。`/usr/bin/ISS.exe` 与 BusyBox 均为 MIPS32 大端 ELF32，o32 ABI，解释器 `/lib/ld-uClibc.so.0`。主程序入口分别为 0x7a7220 和 0x780730。原厂内核均为 Linux 2.6.19。
- 非特权 `unsquashfs` 两次都返回 2，见 `unsquashfs-*.log`。各有 75 个设备文件不能直接创建。构造 newc 时从 `unsquashfs -lln` 恢复了 67 个字符设备和 8 个块设备，无需在服务器创建设备。主测归档逐项核对了内容、链接、权限、属主和设备号，结果见 `image-check.txt`。时间戳统一为 0。额外条目只有 `/lab`、启动和观测程序及两个网卡模块。

## 启动过程与阻塞证据

1. 先在 `~/IotAgentQemu` 目录按指定参数执行 `emu_boot_probe.py`。第一次遇到 `PermissionError: [Errno 13]`，原始目录模式 `dr---w---x` 使解包用户无法遍历部分 Web 子目录。错误见两处 `boot-permission.log`。仅对临时解包目录增加属主读取和遍历权限后重试。两次均识别到 `mipseb`、uClibc、`bus_mode=none`，返回 `NoWebDaemon`，退出码 1。此分支在创建 VM 和写出 JSON 前提前返回，未分配 host_port，未发送请求。两处 `boot.json` 均逐字节复制自对应的 `boot.log`，见 `boot.status`。这个结果仅反映工具没有识别出独立 Web 守护进程。
2. 手动使用 QEMU 10.2.1 的 `qemu-system-mips`、Malta、24Kf、256 MiB、单核 TCG，加载 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 与临时 initramfs。参考 harness 的 Malta/PCnet 配置。用户网络设置 `restrict=on`、仅回环转发，没有挂载服务器磁盘。Go 辅助程序加载同版 `mii.ko` 和 `pcnet32.ko`，启动 ttyS1 观测进程，再 exec 原厂 `/init`。主测的 `/init`、`/etc/inittab`、`/etc/rc`、`ISS.exe` 均保留原内容。
3. 早期试验 `first/` 未在 newc 中写入根目录本身的元数据，exec /init 返回 `permission denied`，随后 PID 1 退出触发 panic。该轮日志从顶层移入 first 归档，原命令中仍保留当时的路径。`diag/` 验证直接进入 `/sbin/init` 可以启动。主测恢复根目录元数据后 `/init` 已直接成功，未触发备用入口。
4. 两份主测 `console.log` 第 142–157 行均显示原厂 BusyBox 1.00 运行了 `/etc/rc`，PCnet 链路正常，应用报错后由 inittab 在 ttyS0 拉起 `/bin/sh`。以下为 2.10.024 的关键原文节选。

```text
mount: Mounting /dev/mtdblock7 on /mnt failed: No such device
[    4.832044] rtcore: version magic '2.6.19 preempt mod_unload MIPS32_R1 32BIT ' should be '4.19.0-21-4kc-malta SMP mod_unload modversions MIPS32_R2 32BIT '
insmod: cannot insert `drivers/net/switch/rtcore/rtcore.ko': Success (8): Success
route: not found
[CmSingleFwReadMagicId #28]Can't read magic id!
[SINGLE_FW Error]:CmSingleFwInit #25 Single FW Board Profile init failed.
```

5. `rc-trace/` 和 `v1/rc-trace/` 仅在另建的内存归档中给 rc 加入设备表、应用启动和退出码打印，差异见各自的 `rc.diff`。两份串口日志第 191–194 行都记录了 `/usr/bin/ISS.exe exit=1`。设备节点存在，但 `/proc/devices` 中没有对应的字符主设备号 200 和块主设备号 31，`/proc/mtd` 也不存在。`rtcore.ko` 的内核版本和 ABI 不匹配，已加载模块中未见 rtcore。BusyBox 的 insmod 文本末尾虽有 Success，内核日志和模块表均表明加载未成功。
6. 直接阻塞点是板卡配置初始化失败。Malta 缺少目标交换机的硬件支持，且未提供与板卡匹配的出厂分区。现有证据不能把 magic ID 读取失败唯一归因到某个分区或某个驱动。继续做真实升级兼容性测试需要匹配的板级设备支持和原始配置环境。没有伪造板卡标识，也没有替换管理服务。

## 原厂内核对照

`kernel-info.txt` 记录了原厂内核包含的 RTL83xx 字符串、`noinitrd root=/dev/mtdblock4 ro rootfstype=squashfs` 和模块版本。当前 QEMU 的 MIPS 机型列表只有 malta 和 none。

- `vendor/` 和 `v1/vendor/` 将解压的内核按镜像头中的装载地址 0x80000000、入口 0x80224000 包装为单段 ELF。QEMU 提示 `Some ROM regions are overlapping`，内核的物理范围覆盖了 Malta 的 prom 区间 0x2000–0x3040，退出码 1。串口文件为空，原文在 `qemu.stderr`。
- 两处 `vendor/direct/` 改用 4KEcR1、128 MiB、通用 loader 直接加载内核原始字节，禁用联网。监视器显示 PC 从 0x80224000 变化，约 6.5 秒内均无串口输出，随后由监视器结束。此轮只验证早期执行，未提供 Realtek 闪存控制器或引导器环境，不能据此认定原厂内核完成了引导。原始记录在 `monitor.log`。

## 网络、日志和复现

- `observer.log` 是 ttyS1 原始记录。按观测程序启动后的 1、5、15、30、60 秒采样，1.10.026 的运行窗口覆盖前四次。`netstat.txt` 摘出原始 `netstat -an` 和 `/proc/net/{tcp,tcp6,udp,udp6}`。两组均无套接字记录。`host-ss.txt` 仅列出对应 QEMU 进程的本地转发端口。
- 在确认转发归属后，curl 以 `Host: 192.168.1.1` 请求 `GET /`。主测结果均为 `curl: (56) Recv failure: Connection reset by peer`。每次的 `curl-*.stdout` 与 `curl-*.stderr` 保留原始字节。stdout 空文件表示没有收到状态行、响应头或正文。`probes.txt` 汇总命令、标准错误、标准输出和退出码。
- `summary.json` 汇总两组主测。`runs.tsv` 列出本次 10 次串行 QEMU 调用，包括两个加载即失败的进程。时间区间经检查无交叠。各目录的 `vm.json` 和 `qemu.command` 保留实际参数、PID 或时间。QEMU 正常被收回时的退出码 0 不能作为固件成功启动的依据。
- `cleanup.txt` 记录样本复核、删除 `_work/`、逐 PID 和转发核对，以及 `pgrep -a qemu-system` 结果。只管理本次创建的进程。运行期间出现过其他任务，环境记录中已省略其命令参数。
- 在同一服务器执行下列命令可按顺序复现。脚本依赖相邻 `scripts/` 源文件、本机已安装的工具链和上文内核。它会新建 `out/replay.*`，动态分配端口，保留本次证据，并拒绝接管已有的 `_work/`。临时文件会在退出时清理。各阶段本次已分步运行，归档脚本通过 Bash 语法和 ShellCheck 检查。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-27/out/commands.sh'
```
