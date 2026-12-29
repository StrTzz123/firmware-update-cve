# B14-10 固件 QEMU 实测记录

2026-12-28，Tsinghua 远程 Linux 主机，目录 `~/lab_runs/B14-10/`。所有端口和时间均来自本次运行，临时端口复跑会变化。

**结论**　通过 QEMU 全系统仿真进入原固件用户空间，GoAhead 可返回登录页。依赖替代内核、模拟配置存储、网卡适配和临时拦截重启。保留真实重启行为时，样本会在 Web 就绪前重启。可用于检查未登录页面的 HTTP 兼容性，暂不能据此判断升级、刷写或重启后的行为。

## 样本与环境

* `sample.fw` 共有 11,915,023 字节。SHA-256 为 `9e4788a3112b7ef0383a17510923ab722d783e4da3b3ed653b288fbfbcf734a5`。原文件仅用于读取。ZIP 中唯一文件为 `ap912c_g1765_1415.all`，uImage 标记为 MIPS OpenWrt Linux 3.3.8。固件默认主机名为 AP912C。
* `binwalk` 识别内层文件偏移 0x170000（1507328）处为 SquashFS 4.0，XZ 压缩。共解出 1022 个文件、104 个目录和 215 个符号链接。`unsquashfs -s` 显示 `xz: error reading stored compressor options from filesystem!`，常规解包成功。另用 `unsquashfs -cat` 直接读取五个入口程序并以 `cmp` 核对，均与解包结果一致。详见 `layout.txt`、`unpack.log`、`verify.txt`。
* BusyBox、GoAhead 和配置守护进程均为 ELF32、MSB、MIPS32 rel2、o32，动态加载器为 `/lib/ld-uClibc.so.0`。SquashFS 的小端格式不代表 CPU 的字节序。`layout.txt` 含完整目录、符号链接、file、readelf -h 和依赖库。
* 全系统 QEMU 使用 `qemu-system-mips -M malta -cpu 24Kf -m 256`，服务器已有的 Debian 4.19.0-21-4kc-malta 内核和 mii、pcnet32 驱动。自行组装的 newc/initramfs 包含原根文件系统、控制台设备、网卡模块和观测脚本。启动路径为 `/init → /etc/preinit → /sbin/init → /etc/init.d/rcS S boot`。未启动样本中的板载 3.3.8 内核。具体版本、内核与驱动散列、启动入口和非敏感默认网络参数见 `environment.txt`。
* 手工各轮 QEMU 使用用户态网络和 `restrict=on`，只向远端本机 127.0.0.1 转发来宾的 80、443。curl 使用固件 LAN 地址作为 Host，禁止代理和自动跟随重定向。根路径返回跳转后另行读取同一来宾的 HTTP 登录页。HTTPS 使用 -k 用于本地握手观察，不验证设备证书信任。未登录、提交表单或执行升级。

## 分轮结果

1. **指定工具**。在 `~/IotAgentQemu` 下运行原始 `emu_boot_probe.py`，参数为解包目录、`--probe "GET /"` 和 `--json`。返回码 0，但 JSON 明确给出 `BootFail`、`ok=false`，耗时 43.539 秒。探测器识别 mipseb / uClibc / uci / /bin/goahead，使用来宾 192.168.0.1。转发 47171→80、33635→443、56269→8080。就绪检查报 `no TCP listener on guest port 80`，GET 报 `ConnectionResetError: [Errno 104] Connection reset by peer`。保留 `boot.log`、`boot.json`、`boot.exit`，工具自行关闭虚拟机。
2. **plain**。使用原固件启动链，不提供 MTD。在 guest 端设置 lo 和 eth0，观察后另试一次直接启动 GoAhead。系统跑到 PID 1 和 rcS，但 `cat: can't open '/proc/mtd': No such file or directory`、`Could not open mtd device` 和 `### NVRAM CRC ERROR ### -> Reset to Factory Default!!!` 反复出现。大量 nvramd reload 进程，内核在约 40.7 秒触发 OOM。80、443 均未监听。HTTP 45775 重置，HTTPS 42989 断管。见 `plain-console.log` 第 163、473、742、1546、2704 行附近以及 `plain-probes.txt`。
3. **config**。固件 S99drayRC 在启动服务前检查 MTD。加入仅供来宾使用的 `mtd.c` 兼容库，通过 LD_PRELOAD 向使用 fopen 的程序提供单一 Config 分区表，使用 1 MiB 内存文件和 64 KiB 擦除块模拟有限的 MTD 操作。由固件自带的 ralink_init 导入 RT2860_default_vlan。可读出 192.168.1.2，原启动脚本自动拉起 nvram_daemon、goahead、telnetd 等。内核实际仍无 /proc/mtd，Factory、Storable 等分区未模拟。网络脚本尝试建桥时出现 `brctl: bridge br0: Package not installed`。中途的 HTTP 41653 和 HTTPS 45409 均超时。最后快照已有 TCP 22、23、9069，未见 Web 监听。
4. **lan**。在 config 基础上将 PCnet 网卡从 eth0 改名为 br0 并配置 192.168.1.2/24，用于单网卡 LAN 兼容。它不具备网桥功能。来宾约 42 秒时的进程及监听见 `lan-guest.log`。串口记录 `qcawifi: Detect failed`、`reboot: DrayTek Generate reboot alert`，随后在 46.015 秒出现 `reboot: Restarting system`，QEMU 因 -no-reboot 退出。40121 和 45047 是转发端口，还未到 curl 步骤，故 `lan-probes.txt` 为空。见 `lan-console.log` 第 189、292、342、394、522 行。
5. **ui**。保留 lan 的所有设置，仅在本轮内存镜像中将原本链接到 BusyBox 的 `/sbin/reboot` 替换为 `guest-reboot.sh`，记录发起进程链后返回失败。未修改解包目录中的链接或厂商 ELF。首次请求在来宾约 42.94 秒，进程链为 init → dray_fwup (PID 563) → sh → reboot。多次重复，见 `console.log` 第 370–380、462–468、684–713 行。**已证实重启请求的来源，触发该请求的具体条件尚未确认**。另有缺失 Storable、Flash read error、无线设备和专有 /proc 节点缺失等错误，不能据此断定是哪一项导致重启。

## Web 与网络实测

来宾 `lo` 为 127.0.0.1，`br0` 为重命名的 PCnet，观测时为 192.168.1.2/24。脚本在启动期间定期重设该地址。第二路串口 `ui-guest.log` 在来宾 42.02 秒记录到 GoAhead 进程，尚未监听 Web 端口。55.89 秒和 80.30 秒均记录到 PID 299 监听 80、443。主串口见 `console.log` 第 549、648–666、714–733 行。

| 远端回环端口 | 来宾端口 | 请求 | 实测结果 | 原始响应 |
|---|---|---|---|---|
| 47289 | 80 | HTTP GET / | HTTP/1.0 302 Redirect，Location 为 /login.asp，curl 退出 0 | ui-http.raw |
| 47289 | 80 | HTTP GET /login.asp | HTTP/1.0 200 OK，Login Page，含响应头合计 2572 字节，curl 退出 0 | ui-login.raw |
| 45401 | 443 | HTTPS GET / | 收到相同路径的 302，但 TLS 读取结束报错，curl 退出 56 | ui-https.raw、ui-https.err |

HTTPS 错误原文为 `curl: (56) OpenSSL SSL_read: OpenSSL/3.5.5: error:0A000126:SSL routines::unexpected eof while reading, errno 0`。仅确认收到了跳转响应头。尚未验证 HTTPS 页面加载、登录或其他 Web 功能。

`netstat.txt` 摘自第二路串口最后一份完整的 `netstat -lntup`。以下为来宾内部监听或绑定，UDP 表示绑定套接字。除两条 Web 转发以外，没有对这些服务发起连接。

| 进程 | TCP | UDP |
|---|---|---|
| goahead | 80、443 | — |
| dropbear | 22（IPv4、IPv6） | — |
| telnetd | 23（:::23） | — |
| tr069_client | 9069 | 9608 |
| dray_apm2 | 4954 | 4954 |
| dray_fwup | — | 67、138、56415 |
| dray_apm | — | 4944 |
| qca11rapm | — | 4947 |
| ntpclient | — | 41228（本轮） |

## 证据和复跑

* `boot.json` 仅表示指定探测工具的第一轮结果。各轮 `*-qemu.txt` 为实际 QEMU 命令，`*-run.json` 包含本轮 PID、转发映射、耗时和退出码。QEMU 退出码 0 本身不表明固件已完全启动。
* `console.log` 为 ui 主串口，`ui-guest.log` 为独立串口上输出的 ifconfig、ps、netstat 和套接字快照。`ss-host.txt` 是主机按本轮转发端口过滤的 ss，不能代替来宾监听表。`probes.txt` 汇总三次 curl 命令、响应与错误。未拼接的 stdout、stderr 分别为 `*.raw`、`*.err`，错误时 stdout 可能为空。
* 在远端运行 `bash ~/lab_runs/B14-10/out/commands.sh` 即可按顺序复跑。通过 `ssh -o BatchMode=yes Tsinghua` 登录后执行。脚本复用同目录下的源码，在 `out/replay-*` 写新结果，沿用原始 sample.fw，已有 _work 时停止以免覆盖。脚本已把本次另行执行的登录页 GET 合入 ui 轮，仅当根路径返回指定跳转时运行。原始记录中的时间和 PID 只适用于本次实测。
* 本次各轮依次运行。plain、config 和 ui 均在完成采集后由父进程发送 SIGTERM 并等待退出，对应 `*-qemu.err` 的 signal 15。lan 因固件重启退出。已用 `pgrep -a qemu-system` 区分本任务与共享主机的其他任务，只检查和清理本任务的资源。最终核查见 `qemu-after.txt` 和 `sample-check.txt`。所有转发已关闭，_work 已删除。
