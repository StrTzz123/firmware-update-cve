# B06-15 ｜ TR321 固件 QEMU 启动记录

**TR321-A 和 TR321-B 均运行到 OpenWrt 初始化完成，首页和 LuCI 登录表单可访问。** 两个硬件版本分别测试，每次只启动本任务的一台虚拟机。实际运行的是 Debian Malta 内核和固件原厂用户空间。原板内核、启动加载器、闪存布局和板载外设尚未复现。没有登录、提交表单、上传升级包或执行升级。

运行地点为 `ssh -o BatchMode=yes Tsinghua` 连接的远端 Linux 主机 `manakaao`，目录为 `~/lab_runs/B06-15/`。下文路径相对该目录的 `out/`。主机记录采用 2026-12-29 UTC+08:00。串口中的秒数从各自内核启动计起，来宾 syslog 的时区可能不同。所有端口均为当次记录，虚拟机已停止。

## 1. 样本、架构与启动方式

`sample.fw` 是 19,459,096 字节的 ZIP。包内提示不同硬件使用不同固件。用 7z 解包，用 binwalk 定位两个镜像中偏移均为 `0x200000` 的 SquashFS 4.0/XZ 文件系统，再用 unsquashfs 分别展开。原始样本 SHA-256 为 `e181c23be01db579e1d751759a2a731ec02917d0462d10244490c40694e77cfe`。

| 版本 | 镜像名 | 镜像内核标记 | 用户空间 | SquashFS |
|---|---|---|---|---|
| A | Bivocom321-21.1.1.50.img | Linux 2.6.36 | OpenWrt 14.07 | 7,770,922 B，2,092 个 inode |
| B | Bivocom321-B1-21.1.0.22.img | MT7628 Linux 3.10.14 | OpenWrt 15.05 | 7,826,156 B，2,158 个 inode |

`layout.txt` 包含 ZIP 清单、镜像哈希、uImage 头、分区偏移、完整文件清单和两组 ELF 头。两版的 `/sbin/init`、`/sbin/procd`、`/bin/busybox`、`/sbin/ubusd`、`/usr/sbin/uhttpd` 都是 MIPS32 小端、o32、动态链接的 ELF32，解释器为 `/lib/ld-uClibc.so.0`。各版的 `startup-layout.txt` 记录版本、inittab、原始 LAN 和 Web 配置节选、启动项、首页哈希。

## 2. 指定探针与 403 排查

在 `~/IotAgentQemu` 下使用 iotverify 的 Python 执行 `emu_boot_probe.py --rootfs ... --probe "GET /" --json ...`。两版均识别为 `mipsel / uClibc / uci / /usr/sbin/uhttpd`。探针只拉起选定服务，结束时自行关闭 VM。它把有响应正文的 403 也记为 `ReachOK`，因此还需核对响应状态和正文。

| 版本 | 第一次 GET / | 按原始权限重解后 | boot_s | 最终探针回环端口 → 来宾端口 |
|---|---|---|---|---|
| A | 36507，403 | ReachOK，200 | 17.818 | 58357 → 80，58977 → 443，58341 → 8080 |
| B | 36121，403 | ReachOK，200 | 16.762 | 48091 → 80，55479 → 443，58937 → 8080 |

首轮工作目录使用 `umask 077`，解出的 `/www/index.html` 和 `/www/cgi-bin/luci` 分别为 0600 和 0700。两版均收到 `HTTP/1.1 403 Forbidden` 和 `You don't have permission to access / on this server.`。在私有工作目录内仅对解包子进程用 `umask 000` 后，文件恢复到镜像标明的 0644 和 0755，原命令复跑成功。两次首页文件 SHA-256 一致，说明内容没有变化。证据见各版 `initial/`、`web-modes.txt`、`index-comparison.sha256` 和 `boot.json`。未修改样本或 Web 文件。探针的端口转发列表表示 QEMU 配置，不能据此判定 443 或 8080 上有服务。

## 3. 原厂 init、串口和 HTTP 实测

使用 `qemu-system-mipsel` 10.2.1，TCG，Malta/24Kf，256 MiB RAM，`~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta` 和同版本的 mii、pcnet32 模块。将解包后的原厂文件按目录结构和权限放入临时 newc initramfs，属主统一为 0:0，时间戳归零，不含扩展属性，根为可写 RAM。添加最小串口设备节点及 `/lab` 采集脚本和网卡辅助文件。无物理盘或宿主目录挂载。

- 内核通过 `rdinit=/lab/start` 启动。脚本在 ttyS1 启动观察进程，然后 `exec /sbin/init`。原厂 preinit、procd 和 rcS 处理服务启动。没有手工启动 uhttpd。ttyS0 记录内核及串口，ttyS1 保存采样命令的原始输出。辅助程序 busd 只用 `--insmod` 加载网卡模块。
- 两版原配置将 LAN 设到 `eth2.1`。初始采样中只有 lo 和 PCnet 的 eth0，eth0 没有 LAN IPv4 地址。此时 uhttpd 已监听。观察脚本把 `192.168.1.1/24` 临时配到 eth0，不改原厂配置。QEMU user 网络设置 `restrict=on`，只将 80/TCP 转发到远端主机的 `127.0.0.1`。
- 两版主测均见 PID 1 为 `/sbin/procd`，`/tmp/sys_booting` 先出现再消失。A 的 `console.log` 第 194 行、B 的第 169–170 行打印完成标记。补采的 `A/recheck/messages.log` 第 312 行、`B/recheck/messages.log` 第 301 行都记录了 `procd: - init complete -`。
- curl 仅访问回环转发，Host 为 192.168.1.1，使用 HTTP/1.1 GET，保留响应头和分块编码。首页是 HTML meta refresh，手动跟随其明确指向的 `/cgi-bin/luci`，确认返回带密码输入框和 Login 按钮的表单。没有请求其他页面。首页完整响应 606 字节，正文 419 字节，逐字节等于镜像中的 `/www/index.html`。LuCI 完整响应 2,185 字节。

| 版本与轮次 | 主机起止时间 | QEMU PID | 回环端口 → 192.168.1.1:80 | 首次 curl 距 QEMU 启动 | GET / | GET /cgi-bin/luci |
|---|---|---:|---|---:|---|---|
| A 主测 | 01:46:56–01:47:47 | 3707755 | 38073 → 80 | 38.83 s | 200 | 200 |
| B 主测 | 01:47:50–01:48:42 | 20471 | 43875 → 80 | 33.62 s | 200 | 200 |
| A 补采 | 01:49:32–01:50:28 | 979806 | 33117 → 80 | 42.83 s | 200 | 200 |
| B 补采 | 01:50:30–01:51:15 | 1514506 | 37135 → 80 | 32.82 s | 200 | 200 |

上表时间包含等待启动脚本和网卡配置的时间，不能用作 Web 服务最早就绪时间。所有手工运行在采集完成后由启动程序向自己的子进程发 SIGTERM 并等待退出，`qemu.stderr` 的 signal 15 对应这个操作，四次退出码均为 0。

## 4. 来宾监听与硬件限制

下表来自来宾的 `netstat -lntup`。两轮的 TCP LISTEN、UDP 绑定端口集合分别与同轮 `/proc/net/{tcp,tcp6,udp,udp6}` 对上。没有对这些端口做额外连接测试。

| 服务 | 传输层与端口 | 绑定 | A | B |
|---|---|---|---|---|
| uhttpd | TCP 80 | IPv4、IPv6 通配 | 有 | 有 |
| dnsmasq | TCP / UDP 53 | IPv4、IPv6 通配 | 有 | 有 |
| telnetd | TCP 23 | 显示为 :::23 | 有 | 有 |
| zebra | TCP 2601 | IPv4、IPv6 通配 | 有 | 未见 |
| ospfd | TCP 2604 | IPv4、IPv6 通配 | 有 | 未见 |
| snmpd | UDP 161 | IPv4 通配 | 有 | 未见 |

两版均未观察到 TCP 443 或 8080 监听。未验证 HTTPS、认证后的管理界面、无线、蜂窝、持久化、闪存擦写或重启。下列情况不会阻止本次 HTTP 登录页响应，但会影响更完整的设备兼容性验证。

- 两版均出现 `hexdump: /dev/mtdblock6: No such file or directory`。采样时 `/proc/mtd` 和 `/dev/watchdog` 也不存在。A 补采日志第 307–309 行含 `Fails to open /dev/mtd3` 和 `Could not open mtd device: rootfs_data`。这限制了对 flash 分区和升级落盘的判断。
- A 报 `Failed to open /dev/gpio`，补采中还有 `Failed to create dhcp listener on eth1`。B 报 `cat: can't open '/proc/device-tree/model': No such file or directory` 和 `Fails to get phy register, No such device`。Malta 的硬件与原板不同。
- A 串口还记录了 `netstat: /proc/net/unix: bogus data on line 2` 等 Unix 套接字解析警告。互联网协议端口已独立核对。
- 主测 `logread` 在 A 报 `logread: can't find syslogd buffer: No such file or directory`，在 B 报 `Failed to find log object: Not found`。两版 `ps.txt` 均显示 syslogd 使用 `-O /var/log/messages`。为此单独复跑并从文件读取。补采各自保留串口、系统日志和 dmesg，不混入主测时序。
- 若干独立的 SSH 状态查询连接曾返回 `Connection closed by 198.18.0.23 port 22`。重新连接后完成核对，运行 QEMU 的会话都正常结束。

## 5. 文件导航与复核

顶层 `boot.json`、`boot.log`、`console.log`、`probes.txt`、`luci.http` 和 `netstat.txt` 均为 A 版对应文件的副本。前两项属于指定探针，其余属于原厂 init 主测，端口不同。按硬件版本分别查看 `A/` 和 `B/`。

| 文件 | 用途 |
|---|---|
| `initial/`、`unpack.log`、`harness.time`、`boot.log`、`boot.json` | 首次 403、解包日志和按原权限重跑的探针证据 |
| `qemu.cmd`、`qemu.stderr`、`images.sha256`、`full.json`、`full.log` | 实际 QEMU 参数、退出信息、内核与临时镜像摘要、curl 命令和计时 |
| `console.log`、`observer.log` | 原始双串口输出，后者包含设置 LAN 前后和 HTTP 后的快照 |
| `ifconfig.txt`、`ps.txt`、`netstat.txt`、`sockets.txt`、`syslog.txt` | 从观察串口原样切出的网络、进程、监听、内核套接字表和 logread 输出 |
| `probes.txt`、`luci.http`、同名 `.stderr` | curl 的原始响应和独立错误流 |
| `recheck/` | 补采的独立运行，含 `messages.log` 和 `dmesg.log` |
| `environment.txt`、`probe_help.txt`、`verification.txt`、`qemu.before`、`qemu.after`、`sample.check` | 工具版本、用法、交叉验证、进程检查和原样本复核 |

仅复核现有结果，无需解包或启动 VM。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B06-15 && sha256sum -c out/sample.sha256 && ~/.conda/envs/iotverify/bin/python -B out/verify.py'
```

如需复跑以下命令，脚本会在本任务的 `out/r.XXXXXX/` 下新建独立目录，复用原样本和已有的远端内核、工具与 IotAgentQemu，重现首轮权限对照、正常探针、原厂 init 及日志补采。它按顺序自动关闭各 VM，删除本轮临时工作目录，保留新的日志。动态端口和 PID 会变化。单条 `qemu.cmd` 引用的临时 initramfs 已随 `_work/` 删除，需通过脚本重建。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-15/out/commands.sh'
```

本次的 `pgrep -a qemu-system` 核查只保留其他任务的 PID 与程序名，没有终止它们。样本复核一致，工作目录已删除。
