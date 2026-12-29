# B05-21 固件全系统仿真记录

2026-12-28 UTC · Tsinghua · `~/lab_runs/B05-21/`。除标明的来宾路径外，文中的相对路径均从本目录的 `out/` 算起。日志时间以 `run.log` 的 UTC 时间或串口的开机秒数为准。

**最佳结果**　固件的 systemd 229 到达 `multi-user.target`，状态为 `degraded`。手动启动固件自带的 mini_httpd 后，`127.0.0.1:39795 → 192.168.0.1:80` 返回原版首页，正文与镜像内 index.html 完全相同。该端口已随 VM 关闭。首选查看 [最终串口日志](systemd-compat/console.log)、[来宾端口](systemd-compat/netstat.txt)、[原始 HTTP 响应](systemd-compat/probes.txt) 和 [校验记录](replay-ZbZI2jce/verification.txt)。

本轮使用替代内核、内存文件系统和临时服务身份。厂商的 BusyBox 启动路径仍会重启。先前各轮未取得动态 WebManager 的有效响应，最终 systemd 轮次只验证了首页。未进行登录、升级包上传、写入闪存或升级测试。

## 启动与 HTTP 证据

| 阶段 | Tsinghua 回环端口 → 来宾 TCP | 观察及原始证据 |
|---|---|---|
| 指定探针 | 33145 → 80，50225 → 443，35507 → 8080 | `boot.json`、`boot.log`、`boot.exit`。进程退出码为 0，业务结果为 `BootFail`，`ok=false`，耗时 62.444 秒。选中 `/usr/sbin/httpd`，它链接到 `/bin/busybox.nosuid`。HTTP/1.0 404，正文 124 字节。独立 curl 的完整响应在 `harness-curl.txt`。后两个端口只有宿主转发记录，未确认来宾服务。 |
| 首次自建 initramfs | 54819 → 80 | `attempt1/`。内核交给 `/sbin/init`，但附加归档漏了 `lab` 父目录，模块与观察脚本均报找不到文件。核实 PID 与路径后单独终止，修正打包再启动。 |
| 保留原厂管理进程 | 41061 → 80 | `with-perleinit/`。原有启动命令保留，将 inittab 中输出到 null 的项改为串口可见。首次快照没有 TCP/UDP 监听，补启 mini_httpd 后 GET / 成功，访问管理入口时 curl 52。串口记录 `[   27.886077] reboot: Restarting system`。 |
| 诊断启动，无 HTTP | 32991 → 80 | `diagnostic/`。按固件 inittab 注释启用 `perleinit perleinit.log`，另补齐 /var/volatile/log 和 tmp。串口多次出现 `exited. Scheduling for restart.`，到 90 秒上限停止。未取得具体退出原因。 |
| 保留原始启动命令，无 HTTP | 48977 → 80 | `control/`。没有手动启动 Web，也没有发请求。启动序列达到 prodinit、rcS、perleinit，采样未见 TCP/UDP 服务，随后 `[   26.640308] reboot: Restarting system`。重启可在无请求下复现。 |
| BusyBox Web 验证 | **57911 → 80** | 本层 `console.log`、`netstat-before.txt`、`netstat.txt`、`netstat-final.txt`、`host-ss.txt`、`probes.txt`、`webmanager.txt.stderr`、`run.log`。PID 1 为 init，mini_httpd PID 296 在 :::80 监听，IPv4 转发实测通。关机前仍有监听，41.906 秒主动关机。 |
| 固件 /init 路径 | 53561 → 80 | `systemd/`。systemd 229 到达 Basic System。首次适配删除了缺失的 MMC 挂载项，末行处理使 /product 仍为内存根目录下的普通目录。到关机前 multi-user.target 仍为 inactive。手动启动 mini_httpd 后首页 200，管理入口 curl 52，串口记录 manage.cgi 收到信号 11。 |
| systemd 延长观察 | 40583 → 80 | `systemd-wait/`。移除缺失的 MMC 挂载项，确认 tmpfs 挂载到 /product，改用静态网络。ttyAMA0、ttyO2、ttyS2 的设备单元等待超时，日志、D-Bus 等服务失败，14 个作业待处理。到 192.730 秒关机时 multi-user.target 仍为 inactive。补启 Web 后 GET / 返回 200。 |
| systemd 限制服务重试 | 43115 → 80 | `systemd-once/`。临时设置 networkd、logind、resolved、timesyncd 的 Restart=no，默认启动超时调为 25 秒。仍有 7 个失败单元和 13 个待处理作业。journal 明确报告缺少 systemd-network、systemd-timesync 用户和 systemd-journal、utmp 组，D-Bus 建连超时。手动 Web 首页仍为 200。 |
| 从空目录重复 Web 验证 | 36337 → 80 | `replay-qSJuZ8CM/` 和 `replay.log`。独立运行 `commands.sh web`，首页 200，文件逐字节一致，管理入口再次超时。 |
| **最后一轮 systemd 适配** | **39795 → 80** | `systemd-compat/` 指向 `replay-ZbZI2jce/systemd-compat/`。内存中补充仅供守护进程使用的身份后达到 Multi-User System，`is-active` 为 active，作业队列为空。手动启动 Web 前无 TCP/UDP 监听，启动后 PID 290 在 :::80 监听，GET / 返回 200。 |

## 最终 systemd 状态

`systemd-compat.sh` 延续空的 tmpfs /product、静态网卡和限制重试的设置。只在来宾内存里补充缺失的 systemd-timesync、systemd-network、systemd-resolve、messagebus 四个锁定且不可登录的系统用户和对应组，另补 utmp、systemd-journal 组。服务器账户和样本均未修改。来宾进程快照可见 journald、udevd、timesyncd、dbus-daemon、networkd、logind、klogd、agetty 和 rngd。启动日志中出现过 telnetd.service 和 thttpd.service 的启动提示，netstat 未显示相应的监听端口，故不计为可用服务。

`systemctl --failed` 列出 busybox-syslog.service、ldconfig.service、systemd-resolved.service 和 syslog.socket。镜像缺少服务配置引用的 /sbin/ldconfig，resolved 报 `Could not create manager: Permission denied`。另有若干 udev 组缺失和串口设备等待超时。未将这些现象归为单一故障。板级数据和管理后台仍不完整，当前环境能验证启动和静态首页。

所有宿主端口均为本轮临时端口，仅绑定 Tsinghua 的 127.0.0.1。自建 VM 使用 QEMU 用户态受限网络，来宾 eth0 地址为 192.168.0.1/24。宿主 ss 显示 QEMU 转发，来宾 netstat 才用于判断实际监听服务。各轮 `*.stderr` 与 `qemu.stderr.log` 为空时表示该输出流没有内容。GET 的原始头和正文保存在同一文件，失败时保留空的标准输出和对应的错误文件。

## 镜像与适配范围

- `fit.py` 直接读取 U-Boot FIT 的内嵌 data 属性。样本为 IOLAN V 5.0.G4，配置 conf@1。kernel@1、fdt@1、ramdisk@1 起始偏移分别是 272、4656940、4752520，三段 MD5 与 FIT 内记录一致。`fit.txt` 与 `layout.txt` 保留原值和文件类型。原始样本共 41,330,688 字节。
- 原厂 Linux 4.4.32，设备树 TI AM5718 IDK。原内核的 `CONFIG_ARCH_VIRT`、`CONFIG_VIRTIO_NET`、`CONFIG_VIRTIO_MMIO` 均未启用，当前 QEMU 无该板型。见 `firmware-kernel-config.txt` 和 `machines.txt`。未声称引导了厂商内核或硬件引导程序。
- ramdisk 是 XZ 压缩的 SquashFS 4.0。普通用户运行 unsquashfs 退出码 2，73 个字符设备及 14 个块设备未能创建，原文见 `unsquashfs.log`。镜像清单包括这些节点。实解目录清单、BusyBox、systemd、prodinit、perleinit、mini_httpd 和 manage.cgi 的 file / readelf -h 见 `layout.txt`。用户空间为 32 位小端 ARM EABI5、硬浮点、glibc，解释器 `/lib/ld-linux-armhf.so.3`。
- 自建 VM 使用 qemu-system-arm 10.2.1，TCG、virt、cortex-a15、单核、768 MiB RAM。服务器已有的 Debian 6.1.0-50-armmp 配合对应的 virtio_mmio、failover、net_failover 和 virtio_net 模块。用 newc 打包解出的用户空间，归属统一为 0:0，原始 UID/GID 见 SquashFS 清单。每次启动均从内存副本开始，没有持久化磁盘。环境和内核哈希见 `environment.txt`。
- `lab-init` 挂载 devtmpfs、proc、sysfs，加载网卡模块并设定静态 IP，再交给厂商 PID 1。BusyBox 轮次使用 `/sbin/init` 及固件 inittab，另一条路径用 `/init` 对应的 systemd。原始内核模块、MMC 与板载外设没有在 virt 上复现。来宾串口可见 `mount: mounting /dev/mmcblk0p3 on /product failed: No such device`、TI 无线模块缺失等错误。内存中的空 /product 不包含设备数据。缺失的硬件和服务是兼容性限制，未确定触发重启的单一原因。
- Web 验证轮次对 inittab 的改动见 `inittab.diff`。保留原有 sysinit 命令，补充 /product 的 tmpfs 和 /var/volatile 目录，省略 perleinit 的 respawn 项。监测脚本 `observe` 检查 80 后运行 `/usr/bin/mini_httpd -D -C /etc/mini_httpd.conf -p 80`，站点目录是 `/usr/www/root`。串口出现 `bind: Address already in use` 及 chroot 提示，但后续 netstat 和 curl 都确认了 80 可用。未用其他 HTTP 服务器代替固件程序。
- `GET /` 返回 `HTTP/1.1 200 Ok`，服务标识为 `mini_httpd/1.23 28Dec2015`。正文 334 字节，逐字节比对见 `verification.txt`。页面用 JavaScript 跳转至 `manage.cgi/`。BusyBox Web 轮次请求 `GET /manage.cgi/`，curl 退出码 28，7 秒内接收 0 字节，最后一次 ps 中仍有 manage.cgi。静态页可用不代表管理后端已就绪。

## 复现与日志索引

在客户端使用下面三条命令中的一条。第一条完整复跑主要轮次，第二条只复跑 BusyBox Web 验证，第三条只复跑补齐服务身份的 systemd 验证。每次复跑先核验样本，在任务目录的 `_work/` 内暂存样本副本及中间产物，将本次输出写入新的 `out/replay-*/`。如已有工作目录，脚本会退出以保留现场。结束时检查本任务进程并清理临时目录。首次打包失误仅保留证据。重跑时端口、PID、时间和日志顺序可能变化。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-21/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-21/out/commands.sh web'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-21/out/commands.sh systemd'
```

- `commands.sh` 串联各脚本。首次按指定参数运行探针的原命令见 `probe-original.sh`，初次独立 curl 与 ss 命令见 `commands.sh` 注释。复跑用 `probe.sh` 把日志定向到新目录。探针创建的临时串口套接字由工具自己管理，关闭时删除。原始探针输出为 `boot.log` 和 `boot.json`，这个阶段没有完整串口日志。
- 自建轮次的 `launch.py` 按顺序启动，独立记录 `run.log`、`console.log` 和 `qemu.stderr.log`。前者含实际命令、PID、端口和退出结果。串口日志含内核、启动、挂载、进程、接口及 netstat 输出。`netstat*.txt` 保留两条标记之间的原始字节，少数轮次夹有同时写入串口的启动信息。`host-ss.txt` 与 `harness-host-ss.txt` 来自服务器。
- 脚本使用 `-no-reboot`，因此来宾主动重启同样可能显示 QEMU 正常退出。实际重启或关机以串口为准。除初次手动停止外，脚本只管理自己启动的子进程。检查结果见 `cleanup.txt` 和 `sample.sha256`。

