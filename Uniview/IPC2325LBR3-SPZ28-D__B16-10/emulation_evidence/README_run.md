# B16-10 固件 QEMU 启动记录

2026-12-28，Tsinghua 远端 Linux，工作目录为 `~/lab_runs/B16-10/`。主机记录时间为 UTC，固件应用日志比 UTC 快 8 小时。

**系统部分启动。** QEMU ARM 全系统仿真运行了原厂 BusyBox init、rcS 和网络脚本。原厂应用在读取设备出厂信息时停止正常启动。单独启动中间件并补入默认配置后，主程序仍因板级驱动初始化失败退出。未取得 Web 首页或可供升级兼容性测试的在线接口。没有提交升级请求或执行写入固件的操作。

## 样本和首轮工具

- `sample.fw` 共 16,048,264 字节，SHA-256 为 `4e4cc399bbc5ccd5be60725573ffc85819c74570b2069b893c41b5710394eafa`。版本为 `IPC_D1202-B0007P72D1904C82`，内部版本为 `DIPCV100R002B02D007SP72C82`。
- 先用 7z 解开 ZIP 和其中的 `customize.zip`。语言包单独解出，未把它当作出厂分区。用 unsquashfs 解开 `program.bin`，得到小端 SquashFS 4.0、XZ、744 个普通文件、72 个目录和 190 个符号链接。原始文件树、权限、链接目标和 ELF 信息见 [layout.txt](layout.txt)，解包计数见 [unpack.log](unpack.log)。
- `/program/bin/mwareserver` 和 `/bin/busybox` 均为 ARM ELF32 LSB，EABI5，armhf，解释器为 `/lib/ld-uClibc.so.0`。工具报告的 libc 列表同时含 glibc 和 uClibc。程序实际解释器见 `file` 输出。
- 先在 `~/IotAgentQemu` 执行指定的 `emu_boot_probe.py`，参数为 `--rootfs "$HOME/lab_runs/B16-10/_work/rootfs" --probe "GET /" --json "$HOME/lab_runs/B16-10/out/boot.json"`。工具返回 `NoWebDaemon`，退出码 1，`web_daemon` 为空。该分支在启动 QEMU 和写入 JSON 前返回，未产生 host_port 或响应。[boot.log](boot.log) 是合并输出，[boot.json](boot.json) 是原样复制的标准输出 JSON，[boot.exit](boot.exit) 保存退出码。

## 启动过程和证据

1. **原厂内核。** 去掉 `uimage.bin` 的 64 字节 uImage 头，使用原厂 Linux 3.18.30 zImage 和原厂根文件系统生成的 initramfs，在无网卡的 ARM virt 上尝试启动。18 秒时超时，退出码 124，串口 0 字节。见 [vendor-qemu.log](vendor-qemu.log) 和 [vendor-console.log](vendor-console.log)。没有可据以定位停机指令的内核输出。内核中有 `MStar Infinity3 (Flattened Device Tree)` 和 `mstar,infinity3`，本机 QEMU 的机型列表中没有匹配的板型，板级差异是可能原因。[platform.txt](platform.txt) 保存模块版本、内核标识和机型列表。首次读取内核内嵌 XZ 数据命中了自解压程序里的标记，错误保留在 `platform-first.log`，复核后从偏移 14477 成功解出内核。
2. **通用内核，保留原厂启动顺序。** QEMU 10.2.1，ARM virt、Cortex-A15、TCG、512 MiB，使用服务器的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。重新解包保留权限，构建属主为 root 的内存根文件系统。附加的 `/lab/init` 加载匹配的 virtio 模块，然后 exec 原厂 `/sbin/init`。在原始 inittab 末尾新增一次性观测脚本，原厂启动脚本和程序保持原样。[console.log](console.log) 第 190–222 行记录 virtio、rcS、S80network 和 DHCP 分支。第 223–250 行可见 `/proc/mtd` 只有表头，`/dev/mtd_clinfo` 等链接指向 `/dev/`，`/tmp/manuinfo` 大小为 0。第 278 行可见 PID 1 为 init。
3. **正常流程为何提前结束。** [startup.txt](startup.txt) 记录了原始行号。`/program/bin/init.sh` 第 40–74 行尝试从出厂数据读 `PROTOTYPE_NAME`，名称为空时准备临时工具、启动 udhcpc 并 `exit 1`。串口出现 `begin to start udhcpc`。这一分支没有执行第 217 行的 property_service 和第 420 行的 mware_init.sh。另有 `bootver` 缺失及 `mount: can't find /program in /proc/mounts`，内存根文件系统里的 /program 是普通目录。
4. **单独启动原厂中间件。** 在新的虚拟机里，首份快照后运行 [diagnostic.sh](diagnostic.sh)。[diagnostic/console.log](diagnostic/console.log) 第 345–349 行可见原厂工具查询结果为 `unknown`，property_service 启动成功。随后执行原厂 mware_init.sh。脚本返回 0，但状态文件仍为 `state: [0]`，中、后期快照只看到 property_service、maintain、daemon 等，没有持续运行的 mwareserver。第 591–592 和 695–696 行分别记录两个网络套接字。
5. **默认配置复测。** 在另一台按顺序启动的虚拟机里，[factory.sh](factory.sh) 执行原厂的属性初始化和 cfgtool 准备段。cfgtool 在无设备型号时选用 `UNIPC-C`。将它生成的 `/config/default_cfg.xml` 仅在来宾 RAM 中复制为 `/config/config_a.xml`，直接运行并等待 mwareserver，以获得独立退出码。这一轮未另外启动 maintain 或 daemon。[factory/console.log](factory/console.log) 第 393–402 行记录配置已就位、主程序退出码 1，第 511、532、627–629 行记录以下错误。串口中应用日志由观测脚本稍后打印，判断先后顺序时以应用时间戳为准。

```text
Open /dev/manuparse failed [No such file or directory]
Get manuparse product type failed
Product Info Init Fail!
DRV_Load Base fail
```

原厂 `kmanuparse.ko` 的 vermagic 为 `3.18.30 preempt mod_unload ARMv7 thumb2 p2v8`。启动脚本按运行内核版本查找模块，并需要出厂数据里的型号和构建信息。通用内核没有对应模块和可用的 `/dev/manuparse`。本次没有强行加载异版本驱动或伪造板级响应。补充默认 XML 仍无法完成产品信息初始化。继续做原厂 Web 和升级流程验证需要能提供正确出厂数据及板级设备接口的环境。其他硬件依赖还未验证。

## 服务与 HTTP

三轮通用内核均使用隔离的 QEMU 用户网络，`restrict=on`。来宾 `eth0` 为 `192.168.0.13/24`，默认网关 `192.168.0.1`，`lo` 为 `127.0.0.1`。表内端口只在各自运行期间有效。主机 ss 显示的是 QEMU 回环转发，来宾服务以 netstat、进程和 /proc/net 为依据。

| 运行记录 | 主机 127.0.0.1 → 来宾 TCP 80 / 443 | 来宾实测 |
|---|---|---|
| [原厂启动流程](netstat.txt) | 46721 / 56073 | 3 次均仅有 telnetd 监听 `:::23` |
| [中间件诊断](diagnostic/netstat.txt) | 49927 / 39523 | TCP 23，中、后期另有 maintain 绑定 `0.0.0.0:7788/udp` |
| [默认配置复测](factory/netstat.txt) | 56803 / 47565 | 3 次均仅有 TCP 23 |

TCP 23 和 UDP 7788 均未转发。每轮在早、中、晚三个时间点用 curl 访问转发到来宾的 80 和 443，Host 设为来宾地址。9 次 HTTP `GET /` 均返回 `Recv failure: Connection reset by peer`，curl 退出码 56。9 次 HTTPS 请求均在 TLS 握手阶段失败，退出码 35，未发送 HTTP 请求。所有响应文件均为 0 字节。未观察到 80 或 443 监听，也未确认任何可访问的 Web 或升级接口。

`/www` 指向 `/program/www`。静态文件 `index.htm` 引用 `page/common/index_ipc.aac0cb07.htm`，Mongoose 配置写有 80 和 443。这些信息仅来自镜像。

## 记录与复现

- 顶层、`diagnostic/`、`factory/` 各自保留 `console.log` 原始串口、`qemu.stderr.log`、`qemu.cmd`、`run.json`、`host-ss.txt`、`snapshots.txt`、`netstat.txt` 和 `probes.txt`。每个 `*.curl` 保存 curl 标准错误，`*.http` 保存标准输出原始字节。[verification.txt](verification.txt) 汇总 9 份快照和 18 次 curl 结果。
- `factory/*00.log` 是从串口逐段提取的应用日志，保留串口换行。并发输出偶有交错，完整上下文以各轮 `console.log` 为准。
- [commands.sh](commands.sh) 调用同目录的构建、启动、观测和校验脚本。下方命令会在 Tsinghua 重建临时目录并覆盖运行日志，端口与 PID 会动态分配。本文中的行号、端口和时间对应本次运行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash "$HOME/lab_runs/B16-10/out/commands.sh"'
```

- 所有虚拟机串行运行，仅关闭本次启动的进程。已用 `pgrep -a qemu-system` 检查，无本实验残留进程。其他任务的 QEMU 未操作。`qemu.before` 和 `qemu.after` 仅保存 PID 和程序名。[cleanup.txt](cleanup.txt) 确认 `_work/` 已删除，样本 SHA-256 与解包前相同。
