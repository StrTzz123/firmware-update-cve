# B14-08 · DNS-327L 固件启动实测

**Web 登录页可用。** QEMU 全系统模式下，替换内核启动了样本自带的 BusyBox init 和原厂服务。来宾运行到 `system_init` 尾部的 `/tmp/boot_finished` 标记，Lighttpd 返回了固件内的登录页。原厂内核在本次选用的虚拟板型上没有串口输出。缺少实体闪存、存储和板载控制器，不能据此认定设备所有功能或固件升级都可用。

在清华服务器 `manakaao` 上通过 `ssh -o BatchMode=yes Tsinghua` 执行，目录为 `~/lab_runs/B14-08/`。下文文件名相对于 `out/`。主记录使用 2026-12-28 的服务器 UTC 时间。虚拟机内的 RTC 读写失败，固件把日期改为 1999-11-30，HTTP 的 Date 字段也受影响。

## 成功启动与 Web 验证

主记录的 QEMU 进程从 12:03:27.614 运行到 12:04:58.104。来宾的第 4 次快照在运行 65.07 秒时还没有完成标记，第 5 次在 80.40 秒时已看到。约在宿主启动后 90 秒进行了两次只读请求。详见 `verification.json` 和 `last_snapshot.txt`。

| 服务器本机请求 | 原始响应 | 状态 | 正文字节 | 与固件登录页比较 |
| --- | --- | --- | ---: | --- |
| `GET http://127.0.0.1:52327/` | `probes.txt` | HTTP/1.1 200 OK | 10890 | 相同 |
| `GET http://127.0.0.1:52327/web/login.html` | `login.txt` | HTTP/1.1 200 OK | 10890 | 相同 |

两份文件均为 `curl -i` 的原始标准输出，保留响应头和正文，对应 `.err` 为标准错误。响应头为 `Server: lighttpd/1.4.28` 和 `Content-Type: text/html`。按首个 CRLF 空行分离后，正文与样本 `/usr/local/modules/web/pages/login.html` 逐字节相同，SHA-256 为 `102cd2f04219020f0f341947c2ebb8d8db8cf72da6f3a3781a323fa433d01de9`。未提交凭据、上传固件或触发升级。

| 来宾进程 | 来宾地址或端口 | 验证范围 |
| --- | --- | --- |
| lighttpd，PID 824 | TCP 80，IPv4 和 IPv6 | 宿主仅转发 127.0.0.1:52327 至 10.0.2.15:80，已验证上述两个 URL |
| lighttpd，PID 824 | TCP 443，含 10.0.2.15、回环及 IPv6 | 确认监听，未验证 TLS |
| php-cgi，PID 846 | TCP 127.0.0.1:5555 | 与 FastCGI 配置相符，未请求动态接口 |
| mserver、ddp | UDP 24629、62976 | 观察到绑定 |
| avahi-daemon | UDP 5353、37962 | 观察到绑定，37962 为本轮端口 |
| and | UDP 224.0.0.1:24680 和 224.0.0.10:24680 | 观察到组播地址绑定 |

`netstat.txt` 是最后一次来宾 `netstat -lntup` 的原样串口片段。`host_ss.txt` 是按宿主转发端口过滤的 `ss -lntp`，可核对 PID 1651732。`last_snapshot.txt` 还包含 `ifconfig -a`、`ps`、挂载信息和文件状态。原厂 `udhcpc` 在 `egiga0` 上获取 10.0.2.15，回环为 127.0.0.1。还观察到 xmldb、crond、syslogd、dbus-daemon、system_daemon 等进程。

## 镜像和启动路径

- ZIP 内只有 `DLINK_DNS327L.1.10b02(3.13.0319.2018)`。原始 `sample.fw` 为 45128393 字节，SHA-256 见 `sample.sha256`。下面偏移均从 ZIP 内文件的开头计。解包列表、`file`、`readelf -h` 及 ARM 属性见 `layout.txt`。BusyBox、Lighttpd、PHP、主要 CGI 和系统程序都是 ELF32 小端 ARM EABI5，动态解释器为 `/lib/ld-linux.so.3`。
- `parts.py` 按小端偏移与长度切分。0x80 为 Linux 3.2.40 内核，0x2A2380 为 gzip/Ext2 初始根。两个 uImage 的头和数据均通过 CRC 校验。0x48B9A8 是应用分区，跳过 2048 字节才到 0x48C1A8 的 SquashFS 4.0/XZ 超级块。零偏移解包失败的原文也在 `layout.txt` 中。0x2B0A1A8 是 gzip/tar 默认配置。
- `debugfs rdump` 在非特权账户下无法还原部分属主，原文见 `rdump.log`。原有设备条目见 ext2 列表。手工启动前重新按归档权限提取 SquashFS 与配置，纠正首次解包时 umask 077 的影响。用 newc cpio 统一设置属主 0:0，在来宾挂载 devtmpfs。没有给虚拟机接入宿主物理磁盘或闪存。
- 将应用文件置于 `/usr/local/modules`，默认配置置于 `/usr/local/config`，并把去掉 2048 字节前缀的实际 SquashFS 存为来宾 `/usr/local/tmp/image.cfs`。原厂脚本依据该文件存在和大小选择启动分支。文件都在内存根中，配置和写入随关机丢弃。
- 成功环境用 QEMU 10.2.1、ARM virt、Cortex-A15、TCG、单核、768 MiB、Debian 6.1.0-50-armmp 及其匹配的四个 VirtIO/网络模块。新增 `/init` 负责准备设备和网卡、启动观察脚本，然后 `exec /sbin/init`。固件的 `/etc/inittab`、`/etc/rc.sh`、`/usr/local/modules/script/system_init` 和 Web 程序保留原样。关键行见 `reference.txt`。手工启动的网络使用 `restrict=on`，只做 IPv4 回环 HTTP 转发。串口记录里固件自行打印的外联命令不代表外联成功。

## 尝试顺序与错误定位

1. 按要求在 `~/IotAgentQemu` 下运行 `emu_boot_probe.py --rootfs ~/lab_runs/B14-08/_work/rootfs --probe "GET /" --json ~/lab_runs/B14-08/out/boot.json`，Python 来自 iotverify 环境。退出码为 1，原始堆栈在 `boot.log`，末行是 `RuntimeError: MicroVM boot failed: Guest command timed out: export PS1='# '`。此时工具尚未返回 outcome 或 host_port，也未执行 HTTP 探测。没有足够的串口证据进一步断定原因。工具异常发生在写 JSON 之前，现有 `boot.json` 由 `boot_record.py` 根据原始日志和 `harness_process.txt` 补记，保留 null 和来源说明。进程参数中的 35545、49317、44421 只是预设转发。
2. 原厂 zImage + 原始 ext2 ramdisk 在 `virt` 上尝试 15 秒，未收到内核串口字节。超时码 124，`vendor.console.log` 只有 QEMU 的 SIGTERM 说明。原厂内核包含 Marvell Armada370 板型字符串，`machines.txt` 中没有相同板型。板级初始化或串口差异是可能原因，日志不足以确定原厂内核停在哪条指令。
3. 第一次换用 6.1 内核的手工启动保存在 `original/`。早期使用的 `mount` 依赖尚未链接的 libblkid，`ip` 报 `applet not found`，`/dev/null` 不可用导致观察脚本没启动。原厂 init 仍启动了 Web 进程，但网卡未正确配置，宿主 38593 端口的请求报 `curl: (28) Operation timed out after 6002 milliseconds with 0 bytes received`。
4. 在 `virt/` 轮改用 `busybox mount`、`busybox umount` 和固件内独立的 `/usr/local/modules/sbin/ip`，把 eth0 重命名为 egiga0，预设 10.0.2.15/24。串口确认随后 DHCP 也获取同一地址。原厂服务自行启动。顶层 `console.log`、`netstat.txt`、`probes.txt`、`login.txt` 等与该轮原件一致。`invocation.txt` 记录 QEMU 参数，`run.json` 记录每次 curl 参数及退出码。

### 保留的功能限制

| 主记录 console.log 行号 | 观察及影响 |
| --- | --- |
| 190–233、324–339、437–448 | 原厂 init 已运行。检查闪存期间出现 `open flash: No such file or directory`、`Bus error`、`mount: mounting ubi0:config on /usr/local/config failed: No such device`。固件尝试处理 MTD5/6 时设备不存在。无法验证刷写、升级后回读或设置持久化。 |
| 317–322、454–465 | 3.2.40 模块和 6.1.0-50-armmp 的 version magic 不匹配。reg、cryptodev、ufsd 等报 `Invalid module format`。 |
| 477、637–728 | DHCP 成功。RTC 读写超时。缺失 hd_info.xml 后出现 `Segmentation fault`，仅凭串口无法确定崩溃进程。另有 USB 路径缺失、op_server 找不到等错误。 |
| 1046、1147–1277、1296–1348 | 服务启动并检测到完成标记。原厂 inittab 使用 ttyS0，虚拟串口为 ttyAMA0，出现 /bin/login 反复退出。还观察到按键提示和写入错误，未验证长时间运行的稳定性。 |

## 复现与取证

在服务器运行以下命令即可从样本重建。默认只运行成功路径，按顺序重试包括最初工具在内的全部路径可给脚本加 `--all`。脚本为新记录创建独立的 `out/replay.*` 目录，不覆盖上述证据。它使用动态回环端口，完成采样后关闭自己的 QEMU，清理临时目录，并校验输入。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B14-08 && bash out/commands.sh'
```

`layout.sh` 和 `restore.sh` 组装根目录，`base.sh` 和 `pack.sh` 创建 initramfs，`init.sh` 与 `observe.sh` 在来宾执行。`run.py` 管理单台虚拟机和本机请求，`collect.py` 保留原始文件并比对响应。主轮在 `out/virt/`，失败轮在 `out/original/`，同名的 `.log` 记录宿主采样过程。`platform.txt` 包含内核、模块和镜像摘要。

## 复跑与清理结果

清空本次临时目录后，实际运行了上面的默认复现命令，退出码为 0。独立结果在 `replay.BoMKCFGe/` 和 `replay.log`。该轮 QEMU PID 3037198，服务器 UTC 12:06:04.691 至 12:07:36.134，回环端口 38225。来宾运行到 81.28 秒时已见完成标记。两个 GET 均再次返回 200，正文长度和 SHA-256 与主轮及原始登录页相同。复跑的串口中有并发的 `error: write` 插入 netstat 输出，保留未改。查看端口时可优先用顶层 `netstat.txt`。未另行重跑 `--all` 的历史失败路径。

本任务各轮串行运行。所有由本任务启动的 QEMU 已退出，转发端口已关闭。`pgrep -a qemu-system` 的进程概览见 `qemu_before.txt` 和 `qemu_after.txt`，其他任务的参数已省略。清理确认、主轮及复跑的样本一致性见 `cleanup.txt` 和 `replay.log`。原样本与原探测脚本均保留，`_work/` 已删除。
