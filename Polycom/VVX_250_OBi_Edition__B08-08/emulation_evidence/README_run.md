# B08-08 固件全系统仿真记录

2026-12-28，Tsinghua（manakaao），服务器时间 UTC+08:00。所有命令通过 `ssh -o BatchMode=yes Tsinghua` 在远端执行，工作目录为 `~/lab_runs/B08-08`。

**已启动固件用户空间，未完成整机启动。** 原厂 Linux 2.6.27.18 在 QEMU virt 上未见串口输出。以适配 virt 的 Linux 6.1.0-50-armmp 替换内核后，固件自己的 BusyBox init、启动脚本、网络和部分应用进程可以运行。原启动链拉起了升级进程，但未能挂载闪存，未自动启动主应用。补启后主应用运行不稳定，未取得 Web 首页或可用的升级接口。未执行升级、刷写或登录。

主记录是 `full/` 的原始输出。顶层 `console.log`、`netstat.txt`、`probes.txt`、`system.txt`、`devices.txt`、`unix.txt`、`dmesg.log`、`qemu.command`、`qemu.stderr`、`vm.json` 是逐字节副本。跨轮次结果见 `summary.json`，时间和退出状态见 `run.status`。先前已有的用户态仿真文件完整保留在 `previous_user_mode/`，该次结果未计入本次数据。

## 样本与启动路径

- `sample.fw` 为 44,408,165 字节，SHA-256 为 `bf102ca89feab5b83aaf6808004aac7f93ceb0fc52850e2dadbd8ed1dda7f2fe`。解包前后的校验记录见 `sample.before` 和 `sample.after`。
- `binwalk` 在 1688 字节处识别出 ARM uImage，1752 字节处为小端 zImage。由于 `7z l` 报 `There are data after the end of archive`，从偏移 17224 提取 10363166 字节 gzip，再从内核展开后的偏移 102048 解开内层 gzip，得到 17,482,752 字节 CPIO。样本偏移 10380576 起的 zlib 数据解压后跳过 600 字节，得到 37,838,848 字节 UBIFS，使用 `ubireader_extract_files` 解出并放在 `/usr/local`。
- `layout.txt` 含完整清单、启动脚本行号、ELF 头和依赖。主机解包树有 2,975 个普通文件、286 个目录、355 个符号链接。主机侧没有创建 CPIO 内的 89 个设备节点，清单中单列。为工具识别恢复了 UBIFS 副本中 ELF 和脚本的执行位。启动镜像直接使用原始 CPIO（包括节点），从 UBIFS 读取原始模式、UID、GID，按原始文件内容重建应用树，附加本轮的观察脚本。临时镜像不挂载宿主文件系统或磁盘。
- 主程序 `/usr/local/root/obi/obiapp` 是 ARM ELF32 LSB、EABI5、动态链接、解释器 `/lib/ld-linux.so.3`，已去符号。页面目录 `/usr/local/root/obi/webfile/` 含 109 项，包括 `index.htm`。仅确认这些静态资源存在。
- 启动顺序为 `/sbin/init`（BusyBox 1.11.1）→ `/etc/init.d/rcS` → `S45polyLauncher` → `polylauncher` → `polyupdater`。应用入口为 `/etc/rcS.d/launchapp` → `/usr/local/etc/init.d/rcS` → `S90spipguicore` → `obi.sh` → `obid` 和 `obiapp`。

## 分轮实验

| 记录 | 做法 | 结果 |
|---|---|---|
| `boot.log`、`boot.json` | 先在 `~/IotAgentQemu` 运行指定探测工具，传入 `_work/rootfs`、`--probe "GET /"`、`--json` | 退出 1。识别为 armel、glibc，`bus_mode=none`、`supported_by_substrate=true`、`web_daemon=""`、`outcome=NoWebDaemon`。未创建 VM，未发请求，无 host_port。该提前返回分支只打印 JSON，解析核对后逐字节复制到 `boot.json`。 |
| `native.*`、`platform.txt` | 原厂 zImage 自带 initramfs，virt、Cortex-A15、512 MiB、ttyAMA0 | 12 秒内串口 0 字节，timeout 退出 124，stderr 为 `qemu-system-arm: terminating on signal 15`。内核有 BCMRING 板级标识，QEMU 机型列表未找到对应板。没有输出，无法定位原厂内核停止位置。 |
| `baseline/` | 改用 ARM virt 内核，保留原厂 init 链，不补启应用 | init、polylauncher 和 polyupdater 存活。没有观测到应用自动启动。早期脚本中的 uname、mount、umount 查找失败，但后续固件 rcS 完成了 proc 和 sysfs 挂载。BusyBox 报 `netstat: invalid option -- 'p'`，改查 /proc/net，后续轮次用 `netstat -lntu`。 |
| `application/` | 在原启动链之外补跑固件自带的 launchapp | 观察到 D-Bus、os2app、obid 和 obiapp。两次 HTTP 及 HTTPS 检查均无应用响应。 |
| `extended/` | 补 `/ffs0/.phone.d` 到 `/usr/local` 的链接，延长观察并采集线程、设备、Unix 套接字 | 首版 simplefb 报 `No memory resource`。开机 24.37 和 50.43 秒仍有 PID 289 的 obiapp，主线程在 hrtimer_nanosleep。91.47 和 137.39 秒已不在进程表中，polyupdater 仍在。152.81 秒由观察脚本关机。 |
| `display/` | 设备树补齐地址映射。仅此轮把 S45 启动项移出客体的 rcS.d，加入测试参数 `startType=0`，用固件内置 strace 观察应用启动 | 出现 `Welcome to Wind River Linux`，`fb0: simplefb registered!`。应用成功打开 fb0，读取屏幕信息，翻页 ioctl 返回 EINVAL。跟踪末尾明确记录 `+++ killed by SIGSEGV +++`。本轮日志中的 `traced obiapp status=0` 是跟踪器的返回值。 |
| `full/` | 保留 simplefb，恢复原厂 S45 和默认内核参数，补启 launchapp。仅给客体副本的 obi.sh 增加退出码记录，不改应用二进制 | 21.58 和 34.21 秒看到 PID 287 的 obiapp，随后段错误，退出码 139。第 3616 行起做一次文件读取对照。97.58 秒还有第二个进程 PID 505，第 4745–4746 行再次段错误，退出码 139。客体于 112.70 秒正常关机。 |

## 主要阻塞与证据

1. `console.log` 的第 202 行附近显示 PID 1 接管启动，第 225 行报 `NAND flash identification failed (Device not found, 2)`。随后记录 `bspGpioInit: /dev/user-gpio error opening No such file or directory`、`MountNandDisk: /dev/ubi_ctrl does not exist! Aborting` 及 `init /ffs0  Failed, ver 56092.`。客体 `/proc/mtd` 只有表头。应用树来自预装的 initramfs，`/ffs0` 使用易失目录，无法验证闪存读写、分区切换或升级持久化。
2. 原厂驱动使用 `2.6.27.18 preempt mod_unload ARMv6`，替代内核要求 `6.1.0-50-armmp SMP mod_unload modversions ARMv7 p2v8`。加载键盘、BCMRING 显示、音频等模块报 `invalid module format`。原网口初始化还报 `Failed setting ETH phy 0, to mode 0`。virtio 网卡和 simplefb 只能提供通用设备。
3. 第 1567 行是观察脚本补启应用的标记。程序原文为 `[SL] HW Board Dectected VVXEM50`、`[SL]  App Version: 6.4.3.10072`、`Background firmware update: Disabled`。板型是程序在该仿真环境中的报告，不能据此确定目标实机型号。
4. 主记录第 3408–3409 行给出 `Segmentation fault`、`B08-08 untraced obiapp status=139`。独立诊断的 `display/trace.txt` 是多次采样的跟踪末尾，同一时间戳重复出现对应同一次退出。可见 `/dev/mtd2`、`/ffs0/hwdesc.bak`、`/dev/ubi4`、`/dev/ubi5`、`/dev/user-gpio` 等缺失。末段为 `open("/dev/mtd1", O_RDONLY) = -1 ENOENT (No such file or directory)`，随后创建 `/tmp/em_fwv`，再收到 SIGSEGV。以上能确认运行环境缺少板级资源，无法仅凭时间顺序归因到单个文件或设备。

对照时仅在虚拟机内存中将 `/dev/mtd1` 链接到样本中的原装 uImage（偏移 1688，含头共 10,378,820 字节，普通文件权限 0400）。实际分区内容未知，此对照无法提供 MTD ioctl、坏块管理、UBI 卷或设备出厂描述。重试后仍未获得可用服务。若要继续验证升级，需要匹配机型的 NAND 分区和硬件描述、板级驱动及相符的设备模型，或使用匹配的测试实机。

## 服务与 HTTP 观测

主轮次使用 QEMU 10.2.1、virt、单核 Cortex-A15、768 MiB、TCG。通过 `rdinit=/lab/start` 加载同版本 virtio_mmio、failover、net_failover、virtio_net 模块后执行 `/sbin/init`。脚本把客体 eth0 设置为 `192.168.0.1/24`，lo 为 `127.0.0.1`。网络采用隔离的网络命名空间及 QEMU 用户网络 `restrict=on`。QEMU 与 curl 共用这个命名空间，只有当轮存活时可以从内部回环地址访问转发端口。

| 服务器隔离环境内的回环端口 | 目标 | 四轮探测结果 |
|---|---|---|
| 127.0.0.1:39873 | 192.168.0.1:80 | HTTP GET /，curl 56，Connection reset by peer |
| 127.0.0.1:52075 | 192.168.0.1:443 | TLS 握手失败，curl 35，Broken pipe，未发出 HTTP 请求 |
| 127.0.0.1:36915 | 192.168.0.1:8080 | HTTP GET /，curl 56，Connection reset by peer |

- `netstat.txt` 的 5 次 `netstat -lntu` 只有表头。`system.txt` 的 `/proc/net/{tcp,tcp6,udp,udp6}` 同样未见条目。QEMU 接受回环连接只证明转发存在。五轮使用替代内核的实验共 48 次 curl，其中 32 次 HTTP、16 次 HTTPS，全部响应输出为 0 字节，没有 HTTP 状态行。采样不能排除两次检查之间的短时监听。
- 在主轮次看到了 `polylauncher`、`polyupdater`、`dbus-daemon`、`os2app listen`、`obid` 和短时运行的 `obiapp`。D-Bus 和 `/var/tmp/obid_socket` 属于本地 Unix 域套接字。os2app 的等待位置为 `do_msgrcv.constprop.0`，没有观测到对应 TCP/UDP 监听。固件脚本生成了 Dropbear 主机密钥，未见 Dropbear 进程或 22 端口。不能据页面文件或进程名断定 Web 服务已就绪。
- `probes.txt` 按轮次列出实际 curl 命令、stderr、stdout 和退出码。请求设置 `Host: 192.168.0.1`，不经过代理，不跟随重定向。各目录中的 `curl-轮次-客体端口.stdout` 与 `.stderr` 是分开的原始字节流。串口为未改动的 `console.log`，其他客体日志按标记截取。`display/trace.txt` 保存文件、设备和监听相关调用的采样末尾。

## 复现与清理

在能使用同一 SSH 配置的终端执行以下命令。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-08/out/commands.sh'
```

脚本使用 `$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH`。入口 `commands.sh` 调用同目录中的 `prepare.sh`、`native.sh`、`virt.sh`、`mkimage.py`、`addfb.py`、`start*.sh`、`observe*.sh`、`runvm.py` 和 `summarize.py`。其中 `prepare.sh` 在 `~/IotAgentQemu` 逐项传入指定探测参数，外层使用只读宿主挂载和隔离临时目录。重跑输出进入 `out/replay.*`，自动分配端口。启动前检查样本哈希和工作目录，按顺序一次运行一台，无并发启动。串口出现 `B08-08 FINISHED` 后由客体观察脚本关机。QEMU 退出码 0 记录关机结果，应用退出码单独见串口。

本次首次 baseline 准备时，bwrap 试图单独挂载 proc 被拒，原文 `bwrap: Can't mount proc on /newroot/proc: Operation not permitted` 见 `preflight.stderr`，当时尚未启动 QEMU。去掉额外的 proc 挂载后运行成功，故 `run.status` 有两条 baseline 开始时间。生成设备树时输出的 `nic virtio-net-device.0 has no peer` 只来自导出设备树的命令，实际虚拟机使用独立的网络配置。

`pgrep.before`、`pgrep.after` 保存服务器上 `pgrep -a qemu-system` 的结果。其他任务可能在此期间启动或结束，未向这些进程发送任何信号。本次创建的 QEMU 已全部退出，`_work/` 已删除，样本前后 SHA-256 一致。日志中的工作目录和转发端口仅供追溯。

