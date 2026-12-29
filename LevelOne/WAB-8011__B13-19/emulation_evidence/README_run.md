# B13-19 · WAB-8011 固件 QEMU 启动记录

2026-12-28，Tsinghua 服务器，时间为 UTC+8。全部操作通过 `ssh -o BatchMode=yes Tsinghua` 完成。工作目录为 `~/lab_runs/B13-19/`。本文路径相对 `out/`。

**结论**　使用大端 MIPS Malta 内核、临时板卡数据和虚拟网卡后，固件原有的 OpenWrt 启动脚本执行到了 S99 末尾。最终一轮在客户机启动后 **37.72 秒** 到达该位置。原厂 `mini_httpd` 能提供静态首页及 CGI 渲染的桌面登录页。无线、交换芯片、网桥和持久化闪存仍缺失，未做登录、上传、刷写或升级重启测试。

优先查看 [最终串口](full/console.log)、[最终运行命令与状态](full/run.log)、[原始首页响应](full/probes.txt)、[登录页响应](full/desktop-page.http)、[监听快照](full/netstat-late.txt)、[内核 TCP 表](full/late-tcp6.txt) 和 [各轮校验汇总](summary.json)。`out/` 顶层同名日志对应未补板卡数据的首次全系统启动，`board/` 是中间轮，**`full/` 是最终轮**。

## 样本与环境

- `sample.fw` 共 14,343,478 字节，SHA-256 为 `51d7f81e4566ecfd1a0cf8bf1911791f2bdf5963cfbafa977f99237036f02fba`。结束时再次比对一致。
- 7z 解出 `WAB-8011-V1-S-Build20191219100710.ubin`。偏移 0 为 SquashFS 4.0/XZ，偏移 `0xE30000` 为 MIPS OpenWrt Linux 3.3.8 uImage。用 `unsquashfs -processors 2` 提取 1,837 个普通文件、151 个目录和 283 个符号链接。`unsquashfs -s` 报 `xz: error reading stored compressor options from filesystem!`，实际解包退出码为 0，目录清单含根共 2,271 项，与超级块一致。
- `/sbin/init` 指向 BusyBox。`busybox`、`mini_httpd`、`uhttpd`、`parentcgi` 均为 ELF32 MSB MIPS32r2，动态加载器为 `/lib/ld-uClibc.so.0`。SquashFS 头的小端标记与 ELF 字节序分别判断。详见 [layout.txt](layout.txt)、[extract.log](extract.log) 和 [environment.txt](environment.txt)。
- 使用服务器上的 QEMU 10.2.1、`qemu-system-mips -M malta -cpu 24Kf -m 256 -accel tcg`、`~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 及同版本 `mii.ko`、`pcnet32.ko`。未使用原板的 3.3.8 内核启动，也未模拟 U-Boot。内核及网卡模块的哈希见环境文件。

## 启动过程

| 运行 | 实际结果 | 证据 |
|---|---|---|
| 隔离环境预检 | 同时启用 PID 命名空间时，bwrap 挂载 proc 遇到 `Operation not permitted`，Python 尚未启动。去掉该选项，保留独立网络和只读宿主目录映射 | `preflight.log` |
| 指定工具，原始 rootfs | 解析 UCI 时抛出 `ValueError: UCI package name 'dhcp.script' is not addressable on the uci bus`。退出码 1，此次没有产生 JSON 或启动 VM | `boot.log`、`boot.status` |
| 指定工具，临时副本 | 仅在副本的 `/etc/config` 移出 `dhcp.script` 和 `dhcpc_quectel.script` 两个 shell 脚本。工具识别为 mipseb、uClibc、UCI，选择 `/usr/sbin/uhttpd`。33.147 秒，`ReachOK`，`127.0.0.1:60865 → 192.168.188.253:80` 的 GET / 返回 HTTP 200，原始响应 2,094 字节 | `boot.json`、`boot-retry.log`、`boot-retry.status` |
| 全系统，未补板卡数据 | 已进 BusyBox init。两次进程快照均显示 `S15maccheck` 等待 `checkdev_agent`，未看到 S99 标记。此分支已启动 `mini_httpd`，首页返回 200。另有 TCP 23 和 UDP 9000 | 顶层 `console.log`、`ps-original.txt`、`ps-late.txt`、`logread.txt`、`probes.txt` |
| 全系统，临时板卡试验 | 在客机内补入临时板卡文件和 `/rom/etc` 配置副本，39.23 秒到达 S99。用读回结果定位两项 MAC 数据 | `board/board.txt`、`board/observer.log` |
| 全系统，最终复核 | 以两条本地管理的单播 MAC 替代试验数据。37.72 秒到达 S99，66.57 秒再次采样。Web 服务及监听仍在 | `full/console.log` 第 182 行、`full/observer.log` 第 367–373、638–644 行 |

工具的 `boot.json` 来自成功重试，工具关闭 VM 后端口即失效。它为 443 和 8080 也分配了转发端口，不能据此判定 HTTPS 或 8080 有服务。最终全系统快照未见这两个 TCP 端口监听。

## 全系统适配与边界

原始解包树连同两个 DHCP 脚本打包为 newc initramfs。额外归档提供 `/init`、观察脚本、网卡模块和最后一个只记录时间的 `S99zz-lab` 钩子。依次运行固件的 `/etc/preinit`、`/sbin/init`、`/etc/init.d/rcS S boot`，原有脚本和二进制均未改写。PID 1 为 BusyBox init。末尾钩子说明启动脚本遍历到了末尾，晚期快照仍有 rcS 和 logger 进程，个别驱动及服务有错误。

原板脚本从 `/dev/mtdblock5` 读板卡地址。最终轮只在客户机的 devtmpfs 中创建 64 KiB 临时普通文件，偏移 0 和 `0x5006` 分别放入 `02:13:19:00:00:01`、`02:13:19:00:00:02`。将客机 `/etc` 复制到 `/rom/etc` 供初始化读取。未映射任何宿主块设备。该文件没有 MTD 分区、擦写、掉电保持或升级后的重启语义。

客户机原始网络快照中 `eth0` 没有 IPv4 地址。观察脚本先保留快照，再为 PCnet 临时添加 `10.0.2.15/24`。未改 UCI。全系统各轮都在私有网络命名空间中使用 `restrict=on`，仅转发 `127.0.0.1:18139 → 10.0.2.15:80`。curl 与 QEMU 在同一命名空间内，Host 为 `192.168.188.253`。未向外网或宿主其他接口开放服务。

## 最终轮 HTTP 与监听

| 实测 GET | 状态 | 正文及文件 |
|---|---|---|
| `/` | HTTP/1.1 200 Ok | 1,866 字节，与 `/www/index.html` 逐字节相同。原始头和体在 `full/probes.txt`，共 2,089 字节 |
| `/js/config.js` | HTTP/1.1 200 Ok | 19,359 字节，与固件文件逐字节相同。见 `full/config-js.body` 和同名 `.headers` |
| `/cgi-bin/showhtml?page=login.html` | HTTP/1.0 200 OK | 7,624 字节。与登录页模板相比，仅语言和语言显示选项被替换为 `en` 和 `0`。见 `full/desktop-page.http` 和 `full/login.diff` |

页面 URL 取自首页脚本。直接 GET 登录页确认了 CGI 模板渲染，未运行浏览器中的 JavaScript，未提交表单。首页 HTTP 头声明 iso-8859-1，HTML 的 meta 声明 UTF-8，后续可留意浏览器字符集选择。CGI 原始响应头含混合换行，已按原样保留。

| 客机端口 | 进程 | 证据 |
|---|---|---|
| TCP 80 | mini_httpd/1.19，PID 938 | `full/late-tcp6.txt` 中 0050 为 LISTEN，inode 10546 与 `full/late-sockets.txt` 一致。IPv4 curl 成功 |
| TCP 5201 | iperf3，PID 1088 | 同一组文件中 1451、inode 10821 |
| TCP 23 | telnetd | `full/netstat-late.txt` |
| TCP / UDP 53 | dnsmasq | 同上 |
| UDP 161、7001、10477 | snmpd | 10477 是本轮绑定值，中间轮为 25374 |
| UDP 8090、8091 | pctools、pc-manager | 晚期采样出现 |

本固件 BusyBox 的 `netstat -lntup` 输出未列出上述两个 TCP6 套接字，因此另存内核表并按 inode 核对。UDP 仅表示绑定。除 HTTP 外，仅查看客机监听和进程，未做协议交互。

## 错误、原始记录及复现

- `full/logread-early.txt` 记录了 `qcawifi: Detect failed`、缺失 `/proc/mtd`、UCI 解析错误和 `Failed to connect to the switch`。`full/messages.txt` 中有 `add bridge failed: Package not installed` 及 `Cannot find device "br-lan"`。原板无线、VLAN 和网桥拓扑无法按出厂配置工作。
- `full/console.log` 和 `full/dmesg.txt` 中 `mac_traffic` 模块的版本标记为 3.3.8，运行内核要求 4.19.0-21-4kc-malta，模块未加载。串口 ttyS0 记录启动，ttyS1 的 `observer.log` 保留分段原文。系统后期将 syslogd 改为写 `/var/log/messages`，因此 `logread.txt` 报找不到共享缓冲区，已另抓 `messages.txt`。两次抓取之间的系统日志可能不完整。
- [commands.sh](commands.sh) 为重放入口，使用各目录内的 `guest-*.sh`、`run-vm.py` 和顶层 `verify.py`。已经逐轮执行对应命令并检查脚本语法。重放使用新的 `out/replay-*` 目录，避免覆盖历史结果。端口、PID、时间和临时文件哈希可能变化。重放命令为 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-19/out/commands.sh'`。
- 本任务各轮串行运行。工具自动关闭其 VM。三次手动启动均由启动器向自己持有的 QEMU 进程发送 SIGTERM 并等待回收，`qemu.stderr.log` 的 signal 15 为主动停机。各轮 `host-ss-after.txt` 均无转发监听。最终用 `pgrep -a qemu-system` 核对，无本任务残留，未操作其他任务的进程。已删除 `_work/`。见 [cleanup.txt](cleanup.txt)、[validation.txt](validation.txt) 及 [summary.json](summary.json)。
