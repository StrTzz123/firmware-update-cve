# B11-18 固件仿真记录

2026-12-28，Tsinghua 服务器，时间按宿主机 UTC+08:00 记录。全部命令经 `ssh -o BatchMode=yes Tsinghua` 在 `~/lab_runs/B11-18/` 运行，内核与工具从服务器现有路径读取。

**结论：仅启动到固件用户空间。** 通用内核能运行原厂 BusyBox、启动脚本和串口 dsh。主程序初始化失败，未观察到可用的 HTTP 或 HTTPS 服务。当前环境可以复现启动故障，不能据此验证 Web 界面或升级流程。仅请求了根路径，没有提交升级、运行安装脚本或刷写镜像。

## 解包与识别

- 原包 50,716,607 字节，文件头为 `44 48 03 04`。只在临时副本中将前两个字节恢复为 `PK`，7z 解出了 12 个成员。原始 SHA-256 在 `sample.sha256`，收尾比对见 `integrity.txt`。
- uImage 头标识为 NVR5XXX-4K。主 romfs、web、custom 跳过 64 字节，romfs_slave 跳过两层共 128 字节后用 unsquashfs 解包。logo 的扩展名含 squashfs，实际为 CramFS，跳过 64 字节后用 7z 解包。主、从内核均标识为 Linux-3.10.0_hi3536。此次以主系统为启动目标，从系统仅解包，未同时启动第二台虚拟机。
- 主系统的 `/init`、`/bin/busybox` 及 `/usr/bin/Challenge.7z` 中的 `Challenge` 均为静态链接的 32 位小端 ARM ELF。主程序使用 EABI5 soft-float，共 41,383,476 字节。文件列表、程序头、模块版本和校验值见 `layout.txt`。原始输出另见 `binwalk.txt` 和 `unpack.log`。
- 指定的 `emu_boot_probe.py` 首先探测未合并分区的主 romfs。它识别为 `armel`，`web_daemon` 为空，返回 `NoWebDaemon`，退出码 1，未分配 host_port，也没有发出请求。这个分支只打印 JSON，故校验 `boot.log` 是有效 JSON 后逐字节复制到 `boot.json`。用法见 `probe-help.txt`。此结果只说明工具没有识别出独立 Web 进程。

## 启动尝试

QEMU 10.2.1，ARM virt，Cortex-A15，单核 TCG，1 GiB RAM，串口 ttyAMA0。将解出的 web、custom、logo 文件分别预置在内存根目录的 `/mnt/web`、`/mnt/custom`、`/mnt/logo`。未修改原厂 init、rcS、S99rcS、dvrhelper 或 Challenge。所有实验都用内存文件系统，没有向虚拟机提供宿主磁盘、共享目录或外部网络。QEMU 使用 `restrict=on` 或关闭网卡，转发仅绑定服务器回环地址。

| 目录 | 启动条件 | 结果 |
| --- | --- | --- |
| `vendor/` | 去掉两层头的主 zImage，rdinit=/init，无网卡 | 观察 14 秒，串口 0 字节，未确认内核启动。QEMU 机型列表中未见 Hi3536，板级或串口不匹配是可能原因，空日志不足以定位停止位置。 |
| `original-init/` | Debian 6.1.0-50-armmp，加载相同版本的 virtio 模块后 exec /sbin/init | 进入原厂 dsh。早期缺 /dev/null，后台采集未启动。宿主 50977 和 57951 的 curl 超时，本轮未核实网卡顺序，不据此判断来宾监听。 |
| `monitored/` | 补建来宾 /dev/null，调整 NIC 顺序，仍用 /sbin/init | 确认 eth0 对应转发网卡，宿主 60937 和 56271。ps 中未见常驻应用。固件 pidof 报 applet not found，下一轮改用 /proc 进行检查。直接运行主程序返回 139。 |
| `ram-init/` | 使用固件根目录 /init，并在 /mnt/mtd_backup 与 /mnt/mtd 挂载空白可写 tmpfs | 进入 dsh，/proc 确认原厂启动与主程序均已结束后，直接复跑 Challenge 一次，仍返回 139。此轮作为主要记录。 |

每轮由同一控制脚本启动并等待单个子进程结束。三个通用内核测试各运行约 76 秒。各目录中的 `qemu.cmd` 保存实参，`run.json` 保存时间、PID 和返回码，`qemu.stderr` 中的 signal 15 是采集结束后由控制脚本终止虚拟机的记录。QEMU 返回码 0 只表示虚拟机进程已退出。

## 阻塞点和证据

以下行号均指本次 `console.log`。带 `[LAB]` 和 `=== LAB` 的行来自观察脚本，原厂脚本见 `init-scripts.txt`。去掉颜色转义后的索引见 `ram-init/milestones.txt`。

1. 第 197–218 行显示 virtio 模块加载成功，原厂脚本执行到 S99rcS。由于没有真实 MTD 设备，`/dev/mtdblock8/9/10/11/17/16` 挂载失败。第 649–650 行显示预置的 `/mnt/web/index.htm` 和启动时解出的 `/var/Challenge` 均在。第 769–770 行证实两个临时分区可写。它们不含设备出厂持久化数据。
2. 第 265–329 行显示缺少 `/proc/dahua/loadmodules`，厂商驱动有 30 条 `invalid module format`。例如第 277–278 行如下。

```text
[    8.492728] driverbox: version magic '3.10.0_hi3536 SMP mod_unload ARMv7 p2v8 ' should be '6.1.0-50-armmp SMP mod_unload modversions ARMv7 p2v8 '
insmod: can't insert '/var/lib/driverbox.ko': invalid module format
```

3. 原厂 S99rcS 最后调用 `dvrhelper /var/Challenge`。第 538、561–563 行显示解包、资源初始化报错和进入 dsh。第 615 行能看到常驻的 `/bin/dsh`。没有证据表明原厂启动路径成功保活了应用。
4. 第 786–891 行记录一次独立启动。直接运行未修改的 `/var/Challenge` 后进入 main，随后出现以下输出。139 属于这次独立运行，原厂 dvrhelper 的退出码没有单独测量。

```text
main(1, /var/Challenge)
[LIBRES] ERROR  (ResIoctl|69): open /dev/dh_resource failed
[LIBDVR] ERROR  (CmosDevInit|178): Cmos get res fialed
[LIBDVR] ERROR  (CMOSGetCaps|112): cmos getCaps func not exist
[LIBRES] ERROR  (ResInit|448): resource init faild,exit the process
Segmentation fault
[LAB] direct Challenge rc=139
```

最早能稳定复现的应用阻塞点是板级资源初始化。内核不接受原厂模块，设备资源接口缺失，两种 init 和内存分区设置下均观察到同样的失败。仅凭日志无法确定段错误的唯一原因。要验证整机及升级兼容性，仍需能提供 Hi3536 设备接口、匹配驱动和实际闪存布局的环境。

## 网络与原始输出

- 来宾 `eth0 192.168.1.101/24`、`eth1 10.1.0.1/16`、`lo 127.0.0.1/8`。末轮共 5 个完整网络快照，来宾运行时间约 12、24、37、46、61 秒。第 6 轮 ps 输出期间达到采集上限。前一轮有 6 个完整快照。所有完整快照的 `netstat -an` 和 `/proc/net/{tcp,tcp6,udp,udp6}` 均未显示 TCP/UDP 套接字。快照不能排除采样间隔内的短暂活动。
- `ss-host.txt` 显示 QEMU PID 3098815 在服务器回环地址监听，`127.0.0.1:33865 → 192.168.1.101:80`，`127.0.0.1:39277 → 192.168.1.101:443`。这些端口已随虚拟机关闭。
- 虚拟机启动后按宿主时钟约 14、31、55、67 秒各请求一次 HTTP 和 HTTPS 根路径。HTTP 的 `GET /` 均返回 curl 错误 56（Connection reset by peer），HTTPS 在握手阶段失败，curl 错误 35（连接重置或 Broken pipe）。未收到 HTTP 状态行或页面，未确认任何 Web 或升级接口。未用替代服务器托管静态页面。
- 顶层 `console.log`、`netstat.txt`、`probes.txt` 和 `ss-host.txt` 均为 `ram-init/` 同名文件的逐字节副本。netstat 文本由串口标记之间的原文抽出，首段夹有并发启动日志。`snapshots.txt` 包含各完整快照的 ps 与 ifconfig。`results.json` 汇总各轮结果，未采样的轮次以 null 标识套接字记录。

## 重放与清理

在同一服务器、同一样本和工具环境下可运行下列命令。脚本重新生成工作目录及测量日志，会覆盖同名日志，端口和 PID 会重新分配。本说明记载本次结果。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-18/out/commands.sh'
```

控制脚本依次结束并回收每个 QEMU。用 `pgrep -a qemu-system` 对照 PID 和 initramfs 路径复核，未发现本次残留。共享服务器上其他任务的 QEMU 未操作，前后清单只保留 PID 和进程名。已删除 `_work/`，样本 SHA-256 前后一致。详见 `cleanup.txt`、`qemu-before.txt`、`qemu-after.txt` 和 `integrity.txt`。
