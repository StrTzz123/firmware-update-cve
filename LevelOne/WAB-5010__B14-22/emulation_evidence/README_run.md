# WAB-5010 V2 固件 QEMU 全系统仿真

2026-12-28，Tsinghua 远程 Linux 主机 manakaao，时间使用服务器 UTC+8。任务目录为 `~/lab_runs/B14-22/`。下文的文件名相对于 `out/`。

**固件可进入用户空间，HTTP 首页可用，原始开机流程未完成。** 两轮串行启动均由原厂 `mini_httpd` 提供首页。4 次 HTTP GET / 均返回 `HTTP/1.1 200 Ok`，每次正文 1,866 字节，与解包得到的 `/www/index.html` 逐字节相同。补充启动运行到了 S99，但原有硬件检查仍在等待。未验证浏览器脚本执行、登录、动态 CGI、上传、写入闪存或升级重启。

## 样本与选型

- `sample.fw` 是 ZIP，内含 WAB-5010 V2、V2-S、V3、V3-S 四个从偏移 0 开始的 SquashFS 4.0 xz 镜像。按文件名构建时间选择最新的 `WAB-5010-V2-Build20200108101353-EN.ubin` 做两轮仿真。另三版仅列目录和记录哈希，未启动。
- `archive.txt` 保存包内文件、镜像头和各自 SHA-256。`layout.txt` 保存 11 个程序的 file 和 readelf -h 输出、V2 解包清单，以及四版的 unsquashfs -ll 原始权限清单。V2 含 1,847 个普通文件、151 个目录、284 个符号链接。首次解包受 umask 077 影响，实际启动从同一镜像在私有工作目录重新解包并保留镜像权限。见 `unpack.log` 和 `unpack-guest.log`。
- `etc/openwrt_release` 表明目标是 QSDK QCA9558.LN，ar71xx/generic。CPU 用户态为 ELF32 大端 MIPS32r2，动态加载器为 `/lib/ld-uClibc.so.0`。SquashFS 的小端元数据不代表程序字节序。BusyBox 提供 `/sbin/init`。
- `environment.txt` 记录工具版本、内核与模块哈希、原始启动顺序及网络与 Web 配置摘要。固件 LAN 配置为 192.168.188.253/24，原计划以 eth0、eth1 组桥。

## 指定工具的结果

已阅读 `emu_boot_probe.py` 并在 `~/IotAgentQemu` 中用 iotverify Python 运行，参数为 `--rootfs ~/lab_runs/B14-22/_work/rootfs --probe "GET /" --json ~/lab_runs/B14-22/out/boot.json`。退出码 1，见 `boot.exit`。完整标准输出和错误在 `boot.log`，末行如下。

```text
ValueError: UCI package name 'dhcp.script' is not addressable on the uci bus
```

`discover_firmware_profile` 在读取 `etc/config` 时把 udhcpc 的 Shell 脚本当作 UCI 包交给 `parse_uci_config`，含点的文件名被拒绝。此时工具尚未启动 QEMU，未返回 outcome、host_port、响应或原生 JSON。`boot.json` 由 `summarize.py` 事后汇总，标明来源。顶层 host_port 是首轮自建虚拟机的历史转发端口。工具代码与样本均未修改。

## 两次串行启动

使用 `qemu-system-mips` 10.2.1，Malta、24Kf、256 MiB RAM，大端 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`，newc gzip initramfs，控制台 ttyS0。使用通用内核，未运行原板引导加载程序。客体 `/init` 挂载 devtmpfs，加载与内核匹配的 mii 和 pcnet32 模块，启动采样脚本后 exec 固件 `/etc/preinit`，再由原有 `/sbin/init` 根据 inittab 执行 `/etc/init.d/rcS S boot`。在最后加入独立的 S99zzz-b14 观察标记。固件原有脚本和二进制未改动。

| 轮次 | 时间及 PID | 执行情况 |
|---|---|---|
| 原始顺序，日志在本目录 | 17:09:59–17:11:22，3088592 | 进入 preinit、init、rcS，约 21.88 秒时在 S15maccheck，80.10 秒时仍在等待 checkdev_agent，无 S99 标记。 |
| 补充启动，日志在 `extended/` | 17:12:25–17:13:49，406390 | 在内存根中复制 /etc 至 /rom/etc 还原默认配置的读取位置。约 34.73 秒时确认硬件检查未返回，保留原有进程，由独立脚本从 S15qca-hostapd 开始依次调用后续 29 个原厂启动脚本，另加 1 个观察标记。约 57.28 秒时已见 S99 标记，12 个脚本返回非零。 |

第二轮的 S99 仅证明补充序列执行到末尾。末次 `extended/late-ps.txt` 仍可见 S15maccheck 及 checkdev_agent。每个补充脚本的输出和返回码在第二串口 `extended/services.log`。两轮 `run.json`、`qemu-command.txt` 分别记录进程、时间、转发与实际命令行。

### 未能完整启动的原因

1. Malta 没有此板卡的 MTD 分区。第二轮串口确认 `/proc/mtd` 和 `/dev/mtdblock5` 均不存在。原厂 S15maccheck 读取板卡数据出错后进入设备检查分支，启动 mini_httpd，并在前台等待 checkdev_agent。第一轮 `syslog.txt` 中有 `/var/macaddr.conf: line 1: Error:: not found`，也有缺少 `/rom/etc/config/systemconf` 下默认配置的报错。
2. 客体只提供一块 PCnet 网卡。原始日志包含 `add bridge failed: Package not installed` 和 `interface eth1 does not exist!`，无线检测报 `qcawifi: Detect failed`。两轮均先保存客体原始状态，再由观察脚本给 eth0 设置固件配置中的 LAN 地址，启用 lo。未建立原板的网桥、交换机或无线网络。
3. 固件模块目录为 `/lib/modules/3.3.8`。补充日志记录 `mac_traffic.ko` 加载报 `invalid module format`，以及 iptables 表不可用等错误。S50uhttpd 报 `bind(): Address already in use` 和 `Error: No sockets bound, unable to continue`，其脚本返回 0，但未观察到运行中的 uhttpd。第二轮 logread 报 `can't find syslogd buffer`，错误保存在 `extended/syslog.txt`，第二轮启动细节以两个串口为准。

## 监听和 Web 验证

仅使用 QEMU user 网络，`restrict=on`。只把客体 80、443、8080 转发到远程服务器回环地址。curl 禁用代理、使用 Host 192.168.188.253，请求路径仅为 `/`，HTTPS 允许自签名证书。没有访问其他服务。下列历史转发在进程退出后已释放。

| 客体端口 | 首轮 127.0.0.1 端口 | 第二轮 127.0.0.1 端口 | curl 结果 |
|---|---:|---:|---|
| 80 HTTP | 33081 | 46889 | 每轮两次 200 Ok，Server 为 mini_httpd/1.19 19dec2003，含头共 2,089 字节 |
| 443 HTTPS | 42411 | 32831 | 均退出 35，首轮连接重置，第二轮 Broken pipe |
| 8080 HTTP | 35375 | 55305 | 均退出 56，连接重置 |

- 首轮客体还观察到 telnetd TCP 23 和 checkdev_agent UDP 9000。BusyBox 的 `netstat -lntup` 未列出 80。首轮 syslog 报告 mini_httpd 在端口 80 启动，第二轮 `extended/original-tcp6.txt` 与 `extended/tcp6.txt` 中的 `[::]:0050` 为十六进制端口 80，状态 0A 表示监听，inode 9573 对应 `extended/sockets.txt` 的 mini_httpd PID 466、fd 4。IPv4 转发访问成功。
- 第二轮补充启动后还观察到 dnsmasq TCP/UDP 53、snmpd UDP 161、7001、23557，pctools UDP 8090，晚期另见 pc-manager UDP 8091。另有 TCP6 5201 监听，进程中有 iperf3 服务端，未另做该 inode 的进程核对。UDP 数字记录本轮绑定，未验证协议响应。另有 ubusd、sysevent、sqlsocketserver 进程。抓取时未见 443 或 8080 的监听。
- 每轮的 `console.log` 是原始串口，含内核、进程、接口、套接字和 logread 输出。`original-*` 在网络补设前采集，`ready-*` 与无前缀同名文件对应 curl 前状态，`late-*` 是复查。首轮另有 `early-*`，第二轮另有 `services-*`。原始分段保留串口换行。
- `probes.txt` 逐次记录 curl 命令、响应、错误和退出码。单次原始 stdout 见 `*.http`，原始 stderr 见 `*.stderr`。失败时响应文件为零字节。`body-check.txt` 和 `verification.txt` 记录正文比较及日志一致性检查。

## 复现和收尾

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-22/out/commands.sh'
```

`commands.sh` 整理了本次使用的命令。复现时在 `out/replay-*` 写新日志，保留本次结果。需要同目录的 `malta.py`、`summarize.py`、`qemu-logged.sh`、`guest-*.sh` 和 `extended-observe.sh`。端口、PID 和时间依运行变化。原始两轮实际执行，整理后的脚本通过语法检查。

观测结束后启动器向各自的 QEMU 子进程发送 SIGTERM 并等待退出，两个退出码均为 0。对应的 `qemu.stderr.log` 记录信号。使用 `pgrep -a qemu-system` 核对，其他任务的参数已省略，未操作无关进程。样本校验记录见 `sha256-before.txt`、`sha256-after.txt`。工作目录删除与最终检查见 `cleanup.txt`、`qemu-after.txt`。
