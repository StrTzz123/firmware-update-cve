# B04-13 固件全系统仿真记录

在清华服务器 `~/lab_runs/B04-13/` 中执行。日期为 2026-12-28 至 2026-12-29，时间按服务器时区 UTC+8 记录。所有端口均为当次运行时分配，结束后关闭。下表中的“监听”取自来宾，不把宿主机的端口映射算作来宾服务。

## 结论

**可启动至原厂用户态，配合仿真适配可访问 Web 首页。** 最接近完整系统的是 [no-button/](no-button/)，建议先看 [串口日志](no-button/console.log)、[监听记录](no-button/netstat.txt)、[curl 原始响应](no-button/probes.txt) 和 [运行数据](no-button/result.json)。原厂 /sbin/init 为 PID 1，保留原厂服务，使用模拟 NVRAM，在来宾中临时停用物理复位键处理程序，并在未监听时从 /www 补启原厂 httpd。两次 GET / 都返回 HTTP 200。宿主仅开放本机 HTTP 转发。

该配置适用于首页兼容性检查。GPIO、无线驱动、交换机和闪存行为没有完整复现。复位键逻辑未运行，部分内核模块无法加载。未验证升级写入、重启后配置持久化或真实设备上的行为。

## 启动与 HTTP 结果

| 记录目录 | 实验条件 | 宿主机 127.0.0.1 端口 → 来宾 TCP 80 | 观察结果 |
| --- | --- | --- | --- |
| `boot.*` | 指定工具首次运行 | 56915 → 192.168.0.1 | `ReachOK`，25.226 秒，HTTP 200 |
| `recheck/` | 同一工具，关机前采集来宾与 curl 输出 | 50941 → 192.168.0.1 | `ReachOK`，20.042 秒，HTTP 200，来宾只监听 TCP 80 |
| `native/` | 原厂 init，无 NVRAM 模拟，eth0 | 47667 → 192.168.4.1 | 运行 52.15 秒，未见 TCP/UDP 监听，curl 两次重置 |
| `factory/` | 试载出厂配置，包含空结束项 | 37821 → 192.168.4.1 | busd 拒绝配置，未见 HTTP 监听 |
| `seeded/` | 去除空结束项，eth0 | 51417 → 192.168.4.1 | 出现 TCP 23、53，UDP 53、67，无 TCP 80 |
| `assisted/` | 观察原厂启动，再从 /www 补启 httpd -p 80 | 45861 → 192.168.4.1 | 补启前后均见 httpd 僵尸进程，报文件描述符错误 |
| `br0/` | 按 LAN 配置把网卡改名为 br0，未补启 | 37407 → 192.168.4.1 | 71.66 秒内两次 curl 均被重置，TCP 23、53，UDP 53、67 |
| `combined/` | br0、devtmpfs，补启无额外参数的 httpd | 32981 → 192.168.4.1 | 监听过 80，首个请求无响应，第二个连接被重置 |
| `staged/` | 等待初始化，再补启并保存退出状态 | 54817 → 192.168.4.1 | HTTP 监听短暂出现，curl 52、56，记录到复位提示 |
| **`no-button/`** | 模拟无物理复位键，保留 PID 1 和出厂 NVRAM，补启原厂 httpd | **46579 → 192.168.4.1** | **两次 HTTP 200**，TCP 23、53、80，UDP 53、67 |
| [干净复跑](replay-20261229-000303-4109237/summary.json) | `RUN_SET=no-button` 从样本重建 | **41919 → 192.168.4.1** | **两次 HTTP 200**，与上一轮正文哈希和监听端口一致 |

## 样本与仿真条件

- 原样本 `sample.fw` 是 ZIP，SHA-256 为 `4be8733737f95139c67d34df58455b0fad0495548abb8825b73fca9960b5b67a`。解出 `FR200-3x36-STD-VPN-20201225.flash`，10,014,720 字节。0x0 为 uImage，0x40 为 LZMA 内核数据，0x200000 为 xz 压缩的 SquashFS 4.0。内核版本字符串见 `vendor-kernel.txt`。
- `layout.txt` 收录原镜像清单、实际解包清单及 `file`、`readelf -h` 结果。/sbin/init、/sbin/rc、/bin/busybox、/usr/sbin/httpd 均为 MIPS 32 位小端 O32，动态解释器为 /lib/ld-uClibc.so.0。文件系统小端标记与这些 ELF 一致。
- 普通用户执行 unsquashfs 返回 2。输出显示解出 387 个文件、90 个目录、232 个符号链接，50 个字符设备与 13 个块设备因权限未在服务器上创建。原文见 `unsquashfs.log`。自建 newc 时直接按清单写入这些设备的主、次设备号，并添加 /dev/zero 和 /dev/tty。设备节点本身无法提供厂商驱动。
- 所有轮次都运行 `qemu-system-mipsel`，Malta、24Kf、256 MiB、PCnet，使用服务器现有 Debian 4.19.0-21-4kc-malta 内核与 mii、pcnet32 模块。原厂 Linux 2.6.36 内核未在 Malta 上执行。镜像、脚本、编译缓存、NVRAM 临时表和 initramfs 均在本任务目录处理，未改固件二进制。
- 采用 QEMU 用户态网络，`restrict=on,ipv6=off`，所有转发仅绑定宿主机 127.0.0.1。自建启动仅映射 HTTP。没有向宿主机转发或连接来宾的 Telnet、DNS、DHCP 端口。仅发送普通 HTTP 根路径请求，未登录、上传或执行升级。

## 如何判断 Web 可用

原始工具只在虚拟机关闭后写出 JSON，默认只保留响应前 1,200 字节。首轮 `boot.json` 与 `boot.log` 保留其原始输出。通过 `IOT_QEMU_MIPSEL` 调用本目录的 `record-qemu.py`，保留框架使用的串口 socket，同时记录串口并限制联网。两轮均使用工具内置的 NVRAM 适配。框架运行完整来宾内核，但 PID 1 为 /bin/sh，直接在 /www 启动原厂 /usr/sbin/httpd。见 `recheck/ps.txt` 和 `console.log`。

复测使用 `collect.py` 在原 boot 返回、VM 关闭之前调用 netstat、ifconfig、ps 和宿主机 curl。来宾 br0 为 192.168.0.1/24，lo 为 127.0.0.1。来宾 netstat 仅见 0.0.0.0:80。宿主机 `ss.txt` 还列出 34587 → 443 和 42317 → 8080，均为 QEMU 的转发规则，来宾没有对应的监听证据。首轮另两个映射见 `boot.json`。

`curl -i` 原始响应见 `probes.txt`，逐字节保存。状态行为 `HTTP/1.0 200 Ok`，Server 为 httpd，Content-Type 为 text/html。头部加正文 1,818 字节，正文 1,474 字节，标题为 Router。页面引用 `top.asp` 与 `Info.htm`，未对这两个子页面单独请求。只确认首页响应，未验证完整浏览器渲染或升级功能。

## 原厂初始化路径与错误

自建启动从 `rdinit=/lab/early` 挂载 proc、sysfs 与 devpts，加载网卡模块，配置 lo 及 192.168.4.1/24，启动后台观察脚本，再 `exec /sbin/init`。串口每次快照包含 /proc/1/exe、进程、netstat 和 ifconfig。观察脚本不承担 PID 1。来宾的原始 uptime 与宿主启动耗时分别记录，两者起点不同。

1. `native/console.log` 可见 `/dev/gpio: No such device` 和 `ioctl: No such device or address`。约 14.38 秒和 23.71 秒时，内核分别向 radio_timer 和 startservice 发送 SIGSEGV。至来宾约 49.66 秒，PID 1、cron、wland、process_monitor 等仍在运行。mt_wifi、rlt_wifi、imq、xt_IMQ 的 version magic 指向 2.6.36，和 Malta 4.19 内核不匹配。错误表明板级功能有缺口，不能由此断定所有 Web 问题都出自这些模块。
2. `factory/console.log` 记录 `load seed: seed contains an empty or NUL-containing key`。固件 /etc/defaults.bin 为小端计数，键和值各有一字节长度。1,366 条记录末尾有一个空键空值结束项，排除后对重复键采用最后一条，共 1,356 个键。其余值取自固件，未在报告中展开。适配器仅在来宾内存保存变更，套接字改放 /lab，避免随 /tmp 下的 /var 被覆盖。
3. `seeded/` 中原厂 init 读取 LAN 地址 192.168.4.1，HTTP 启用且端口为 80。随后出现 telnetd、dnsmasq、cron、wland 等进程。TCP 23、53 和 UDP 53、67 与这些进程相符，未做协议交互。netstat 的 raw 255 为原始套接字，不能算作 TCP/UDP 服务。
4. `assisted/console.log` 显示两个原厂启动的 httpd 已为 `Z (zombie)`。补启后出现 `accept: Bad file descriptor`，仍无 80 监听。来宾 `lan_ifname=br0` 而网卡名为 eth0。在 `br0/` 仅把 PCnet 接口改名为 br0，未创建物理交换机或真实网桥。两个 httpd 仍退出。以上未成功的请求在相应 `curl.stderr` 中均有 `curl: (56) Recv failure: Connection reset by peer`，空响应文件表示接收了零字节。
5. `combined/` 改用 devtmpfs，在 /www 直接补启不带端口参数的原厂 httpd，并记录套接字系统调用。串口中 sys_bind 与 sys_listen 均返回 0，PID 2450 调用 accept，来宾约 38.03 和 48.54 秒时有 0.0.0.0:80 监听。第一次请求为 `curl: (52) Empty reply from server`，至来宾 64.90 秒时该 PID 已为僵尸且不再监听，第二次为 curl 56。不能单靠先后顺序认定请求是进程退出的原因。
6. `staged/` 延后补启，并让标准流和额外的 3–6 号描述符保持打开。PID 3312 在来宾 59.43 秒时还在监听，71.15 秒时已为僵尸。/proc/3312/stat 第 52 项原始值为 2304，对应正常退出状态 9。此间日志出现三次 `Receiving restore command from resetbutton ...`，随后为 `http(s)d: nothing to do...`。同一份日志后续采样会重复显示。该信息为确认复位键行为提供了依据。
7. `no-button/` 在来宾挂载 devtmpfs，延用 br0 与出厂 NVRAM 模拟。通过文件绑定挂载把 /sbin/resetbutton 临时指向立即正常返回的来宾脚本。该做法模拟无可用的物理按键，不测试按键本身。归档仍含原始程序，服务器文件及样本不变。首次采样后再等 26 秒，确认未监听 80，观察脚本从 /www 补启原厂 /usr/sbin/httpd。这里的适配与前一轮还有采样时刻差异，不能完全排除时序影响。
8. 在 `no-button/console.log` 第 220 行记录补启，第 223、285、346、407 行起的四个快照均显示 TCP 80 正常监听。两次请求分别发生在宿主启动计时 60.70 和 71.29 秒，`first-probes.txt` 和 `probes.txt` 的正文 SHA-256 均为 `e46187655184c885a1833c69a348b091cf7e77d0a72bc536b445f8d83ea3e4ea`，与工具复测一致。来宾 uptime 74.54 秒仍有 PID 3307 的 /usr/sbin/httpd、telnetd、dnsmasq、cron、wland 和 process_monitor。上述证据支持复位键误触发影响了 Web 服务，但未验证真实按键、GPIO 或长期稳定性。
9. 清除首批试验的 _work 后，以 `RUN_SET=no-button` 实际执行了下方复现命令。两次请求发生在 60.24 和 70.34 秒，均为 200，正文和上一轮一致。复跑的 [串口](replay-20261229-000303-4109237/no-button/console.log) 在来宾 73.92 秒仍显示原厂 PID 1 与 PID 3426 的 httpd。[复跑的原始响应](replay-20261229-000303-4109237/no-button/probes.txt) 和 [两轮核查结果](validation.txt) 已保留。复跑与初次解包的六个关键文件哈希相符。完整多轮流程逐步执行过，封装后的脚本以成功配置实测。

## 文件和复现

- `summary.json` 汇总各轮映射、采样时刻、实际端口、curl 退出码及正文哈希。`environment.txt` 记录工具版本和输入脚本哈希。`layout.txt` 详列文件布局。
- `boot.console.log` 和 `boot.qemu.txt` 为首轮串口及 QEMU 命令。顶层 `console.log`、`netstat.txt`、`interfaces.txt`、`ss.txt`、`probes.txt` 取自复测 `recheck/`，与复测的 50941 端口配套。工具串口有命令回显、回车和少量字符交错，原样保留。来宾 netstat 不支持框架使用的全部参数，复测改用 `netstat -ln`，并保存 `recheck/proc.net.txt`。
- 每个原厂 init 试验目录内的 `early.sh`、`observe.sh`、`pack.py`、`run-vm.py` 为该轮脚本快照。`pack.log` 为打包记录，`qemu.txt` 和 `result.json` 有实际 QEMU 与 curl 命令，`ss.txt` 为宿主机记录，`console.log` 为原始完整串口。来宾的 `netstat.txt` 和 `interfaces.txt` 按标记从该串口截取，依时序串接。两次 HTTP 响应依次为 `first-probes.txt` 和 `probes.txt`，详细连接信息及错误为同目录 `first-curl.stderr` 和 `curl.stderr`。QEMU 的正常退出码仅表示控制脚本已回收进程。
- 在服务器执行 `bash ~/lab_runs/B04-13/out/commands.sh` 可按顺序重建环境。脚本要求原样本校验通过，且没有已有的 `_work`。重放写入新的 `out/replay-日期-时间-PID/`，端口与时间会变化。默认跳过已知的空键导入错误，设置 `INCLUDE_FAILED_SEED=1` 可包含该轮。只复现成功配置可用下面的命令。它会自动解包、启动、采集两次 GET /、关闭虚拟机并清理。可在另一个 SSH 会话中查看新目录下的 `no-button/ss.txt` 了解当次端口。

  ```bash
  ssh -o BatchMode=yes Tsinghua 'RUN_SET=no-button bash ~/lab_runs/B04-13/out/commands.sh'
  ```

- 核查清理时仅匹配本次任务目录的 VM。共享服务器上其他目录的 QEMU 进程未干预。清理前后的 `pgrep -a qemu-system` 输出及样本复核见 `qemu.before.txt`、`qemu.after.txt`、`integrity.txt`。所有 VM 串行运行，停止并回收后移除 `_work/`。
