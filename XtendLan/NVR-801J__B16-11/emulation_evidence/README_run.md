# B16-11 固件仿真记录

2026-12-28，在 `ssh -o BatchMode=yes Tsinghua` 连接的远程 Linux 主机上执行。工作目录为 `~/lab_runs/B16-11/`。QEMU 启停记录和 curl 的绝对时间使用 UTC。固件应用自行打印的日期受虚拟 RTC 影响，判断先后以串口顺序和内核时间为准。方括号内的内核时间和 `/proc/uptime` 为来宾启动后的秒数。

**结论为部分启动。** 通用 ARM 内核成功运行原厂 BusyBox init、rcS、网络初始化和 dvrHelper。主程序 Sofia 启动约 3 秒后收到 SIGSEGV 并退出。主轮观察至 125.13 秒，三次检查均未见 TCP 80 或 443 监听。对本机转发端口的三次 `GET /` 都被重置，未收到 HTTP 状态行、响应头或正文。现阶段无法通过此环境验证原厂 Web 界面和升级流程。未提交升级请求，未执行刷写操作。

## 启动和 HTTP 结果

| 轮次和原始文件前缀 | 配置与结果 |
| --- | --- |
| `boot` | 按指定方式从 `~/IotAgentQemu` 运行 `emu_boot_probe.py`。识别 `armel`、`bus_mode=none`、`supported_by_substrate=true`，`web_daemon` 为空，返回 `NoWebDaemon`，退出码 1。未启动 VM，未分配 host_port，也未发送 GET。该分支直接打印并返回，故将 `boot.log` 逐字节复制为 `boot.json`，见 `boot.source`。 |
| `vendor-audio-`、`vendor-` | QEMU 10.2.1 的板型列表没有 HI3520D。用 RAM 从 0x80000000 开始的 vexpress-a15 尝试加载固件 zImage 和组装的根文件系统。第一次因音频参数报 `no default audio driver available`，改用 `-audio none` 后运行 12 秒。串口文件为 0 字节，无法确认原厂内核是否进入用户态。板型、设备和控制台映射不匹配是可能原因，不能凭空日志定位停机指令。 |
| `initial-` | ARM virt + Debian armmp。原厂 netinit 将 eth0 改为 192.168.1.10，原转发 127.0.0.1:51175 → 10.0.2.15:80 失配，curl 两次超时，退出码 28。此轮不作为 Web 可用性结论的依据。 |
| 无前缀的主轮 | `virt,highmem=off`，virtio-mmio 网卡，来宾 192.168.1.10/24，网关 192.168.1.1，转发 127.0.0.1:50907 → 192.168.1.10:80。原厂 init、inittab、rcS 及程序保持原样。三次 curl 退出码均为 56，原文为 `Recv failure: Connection reset by peer`，每次 0 字节。本轮来宾 tracefs 过滤表达式写入失败（rc=255），故另跑 detail 确认进程生命周期。 |
| `detail-` | 相同原厂启动流程，转发 127.0.0.1:43857 → 192.168.1.10:80。启用来宾内核进程和信号事件后只输出 Sofia 相关行。`detail-console.log` 第 417–429 行显示 PID 214 在 19.927809 秒执行 `/var/Sofia`，22.983887 秒收到 `sig=11`，22.990842 秒退出。后一次快照会重复前面的跟踪内容。两次 curl 均返回 56。 |
| `app-` | 单独的前台诊断轮，127.0.0.1:32949 → 192.168.1.10:80。仅在打包此轮 initramfs 时，将 rcS 的最后一条 dvrHelper 调用换为执行固件自带的 `/usr/sbin/app`，保留原始 Sofia。进程以 139 退出，rcS 返回，原厂 init 进入串口登录提示。仅见 23 和 9530 监听，本轮没有运行 dvrHelper。两次 curl 均返回 56。 |

主轮的 `netstat.txt` 来自来宾 BusyBox `netstat -lntup` 及 `/proc/net/{tcp,tcp6,udp,udp6}`，采样点为 30.63、69.89、125.13 秒。`guest.txt` 记录同一轮的进程表、挂载、驱动、网卡和文件状态。三次快照中的 TCP 监听一致，未见 UDP 套接字。

| 来宾绑定地址 | 进程 | 主轮 PID |
| --- | --- | --- |
| 0.0.0.0:23 | telnetd | 202 |
| 0.0.0.0:9527 | dvrHelper | 214 |
| 0.0.0.0:9530 | macGuarder | 200 |

这些监听只存在于隔离来宾中。使用 QEMU 用户网络 `restrict=on`，仅将来宾 80 转发到服务器回环地址。`host-ss.txt` 中的 LISTEN 属于 QEMU。`probes.txt` 包含 curl 命令、时间、原始输出和退出码，另将每次原始 stdout 和 stderr 分开保存为 `getN.http` 和 `getN.curl`。空的 .http 文件表示没有收到任何 HTTP 数据。仅请求 `GET /`，未验证其他 URL。`/mnt/web/index.htm`、`Login.htm`、`DVR.htm` 是已解包并在来宾内确认存在的文件，不能据此认定相应 HTTP 路径可访问。`9578` 只见于 dvrHelper 调用参数，未计作监听端口。

## 解包与平台

- 原始文件 SHA-256 为 `0a50c04d99c181b22f51f8257795af77d23fe4ee8a7de5ae3e49288909c5b4f0`。外层 ZIP 中的 `FW-NVR-801J__V4.02.R11.20150429.bin` 也是 ZIP，`InstallDesc` 标注 Hardware 为 MBD6304T。
- 五份分区镜像均在偏移 0x40 处包含小端 CramFS。`partition-checks.txt` 显示 uImage 数据 CRC 全部匹配，`cramfs-test.txt` 显示 7z 测试均通过。romfs 的 946112 字节尾部为单一字节值的填充，原始警告保留在 `unpack.log`。`parts.log` 保存 binwalk 结果。
- 按 rcS 还原 romfs → `/`、user → `/usr`、web → `/mnt/web`、custom → `/mnt/custom`、logo → `/mnt/logo`。依据 7z 元数据恢复链接和权限。字符设备节点仅在 newc 归档中创建。没有原始可写 MTD 数据，`/mnt/mtd` 保留根文件系统自带目录，内容随 VM 销毁。
- `layout.txt` 收录文件清单、启动脚本、内层 tar 内容和 ELF 信息。主程序由 `/usr/bin/Sofia.tar.lzma` 解到 `/var/Sofia`，大小 10909720 字节，ELF32 小端 ARM EABI5，静态链接，ARMv5TEJ。`/sbin/init` 指向 BusyBox，`/bin/dvrHelper` 指向 dvrbox。
- `kernel.txt` 和 `machines.txt` 保存内核版本、散列、配置摘录与板型。原厂 `/boot/zImage.img` 去掉 64 字节 uImage 头得到 Linux 3.0.8 zImage，包含 HI3520D 标识。通用内核来自 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，每次使用单核 Cortex-A15、256 MiB、TCG。自建 `/init` 先加载匹配内核的 virtio_mmio、failover、net_failover、virtio_net，配置 lo 和 eth0，启动串口采样脚本后 exec 原厂 `/sbin/init`。

## 停止点和限制

主轮 `console.log` 第 203–215 行记录了 `/dev/mtdblock2` 至 `/dev/mtdblock6` 挂载失败和 `insmod: can't insert 'mmz.ko': invalid module format`。原厂模块要求 Linux 3.0.8，来宾实际运行 6.1.0-50-armmp，`load3520D` 在 mmz 处报错。通用内核未启用 CramFS，所需文件已预先放到对应目录，故后续 rcS 仍可读取归档并启动程序。日志还出现 `Open fvideo faild!`、`Open Mtd0 Failed`、`Can't Open /dev/hirtc` 等设备错误。第 339–340 行确认 Sofia 被拉起。不同轮次的 PID 独立。

前台诊断轮的 `app-console.log` 第 353、489–526 行提供了应用输出。以下摘录保留了关键错误文本，原始串口还含 ANSI 控制码。

```text
HI_MPI_VB_SetConf failed 0xa0018010!
open vou device error!
GraphicsCreate(428): HI_TDE2_Open error:0XA0648002
HiGraphicsSetBitBlt(556): HI_TDE2_Bitblit failed! 0xa0648001
GraphicsSetColorKey(833): FBIOPUT_COLORKEY_HIFB
Pic Path:h264dvr.jpg, PicDir:/mnt/logo/*
Segmentation fault
LAB_APP_EXIT=139
```

**可以确认的停止点**是 Sofia 在启动阶段发生段错误。两种启动方式下都记录到 SIGSEGV。前台日志显示程序已进入图形界面初始化，视频缓冲、显示输出和图形设备调用均报错。QEMU virt 缺少相应海思设备，驱动也不匹配。这些是已知的兼容性障碍，仅凭日志无法确定哪一次调用引发段错误。当前结果也不能说明实机上的 Web 服务不可用。若需完成原厂 Web 与升级验证，仍需要具备对应外设的 HI3520D 平台、匹配的内核模块和设备配置。

## 复现及证据

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-11/out/commands.sh'
```

- `commands.sh` 按顺序调用同目录的脚本，复跑写入新的 `out/replay.XXXXXXXX/`，不覆盖本次日志。脚本针对本次样本并先核对哈希。如已有 `_work/` 会中止，防止覆盖其他运行。端口、PID 和时间会随复跑而变化。已修正的音频参数直接用于原内核试跑，历史报错另存。
- `prepare.sh`、`assemble.py`、`layout.sh` 和 `check-parts.py` 处理解包与检查，`probe.sh` 调用指定工具，`kernel.sh` 识别内核。`one.sh`、`mkinitrd.py` 和 `runvm.py` 负责构造内存根文件系统、顺序启动、采集、停止和等待进程。各轮 `*run.log` 含实际命令、宿主 PID、时间及退出信息，`*qemu.log` 收录模拟器自身输出。观察结束后由运行脚本发送 SIGTERM，正常停止时日志中会出现 `terminating on signal 15`。
- 每轮 `*console.log` 为原始串口流，`*guest.txt` 和 `*netstat.txt` 按标记从串口逐字节摘出。`initial-`、`detail-`、`app-` 各自保留探测与宿主监听原文。`verification.txt` 汇总采样、探测和进程时间顺序检查。
- `cleanup.log` 记录按本目录过滤的 `pgrep -a qemu-system`、输入文件哈希复核与 `_work/` 清理。`checksums.before` 和 `checksums.after` 可独立比对。只停止本次启动的进程。
