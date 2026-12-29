# B10-22 固件 QEMU 仿真记录

**结果为可启动到 Web 管理首页，板级仿真不完整。** 最后一次冷启动在替代内核上运行固件自己的 BusyBox init 和服务链。临时镜像中将一个阻塞启动的 QRTR 进程改为后台运行，之后无需手动启动 lighttpd。首页和本地 UI 真实返回了 Linksys Smart Wi-Fi HTML。升级页面要求认证，仅验证了未登录请求。

| 证据 | 结果 |
| --- | --- |
| 首轮 `emu_boot_probe.py` | `BootFail`，见 `boot.json` 和 `harness-console.log` |
| 最终冷启动 | `run3/`，QEMU PID 3725836，宿主机 127.0.0.1:39935 转发至客户机 192.168.1.1:80，已关闭 |
| `GET /` | 200，正文 8,414 字节，HTML 标题为 Linksys Smart Wi-Fi |
| `GET /ui/local/dynamic/index.html` | 200，解码后的内容与根路径相同 |
| `GET /fwupdate.html` | 401，`WWW-Authenticate: Basic realm="admin"`，错误页正文 351 字节 |
| 快速核对 | `run3/http.tsv`、`run3/milestones.txt`、`netstat.txt`、`probes.txt`、`cleanup.txt` |

## 样本和平台

- 运行位置为清华服务器 `~/lab_runs/B10-22`，通过 `ssh -o BatchMode=yes Tsinghua` 操作。时间以下使用服务器时区 UTC+08:00。第一个样本散列记录在 2026-12-29 04:51，`start.txt` 是整理权限、生成布局时的时间。固件启动后会重设客户机时钟，HTTP Date 可能显示 2012 年。按宿主机采样时间和客户机 `/proc/uptime` 对齐事件。
- `sample.fw` 共 64,356,352 字节。SHA-256 为 `f2cc8640e315a922f4c25704dd5807c9017745b13882692f5760fcca315cc957`。FIT 内为 Linux 4.4.60，DTB 标明 Qualcomm IPQ807x/AP-HK14。固件自报产品 `diablo`，版本 `1.0.11.208937`。程序为小端 ELF32、ARMv7、EABI5、软浮点 ABI、uClibc。
- `binwalk` 在 0x600000 找到 UBI，`ubireader_extract_files` 解到 `_work/ubi/1404302797/ubifs`。UBI 镜像序号 1404302797，单卷 ubifs。无特权解包后，`modes.py` 读取 UBIFS inode 恢复低 9 位权限，不做宿主机 chown。共 4,040 个普通文件、397 个目录（含根目录）、770 个符号链接。`layout.txt` 包含完整路径、模式、大小、链接目标和主要程序的 file、readelf -h、readelf -A 输出。另见 `fit.txt`、`binwalk.txt`、`ubi-info.txt`、`unpack.log`、`modes.log`。
- 服务器上 QEMU 10.2.1 的 ARM 机型列表里没有 IPQ807x/AP-HK14，见 `machines.txt`。自建虚拟机用 `qemu-system-arm` 的 `virt,highmem=off`，Cortex-A15、2 核 TCG、768 MiB 内存、Linux 6.1.0-50-armmp。内核与四个 virtio 网络相关模块来自服务器 `~/datasets/kernels/arm_virt`，摘要在 `environment.txt`。
- `pack.py` 将完整 rootfs 和少量引导文件组成 newc initramfs，所有者统一为 0:0，时间戳归零。未挂接宿主磁盘或共享目录。`/lab/init` 装载网卡模块，给 eth0 配置 192.168.1.1/24，启动串口记录脚本并 exec 固件的 `/sbin/init`。BusyBox 作为 PID 1 按原 `/etc/inittab` 调度 sysinit、wait、once。固件服务自行生成 lighttpd 配置。引导依据摘录在 `boot-chain.txt`。
- 所有 QEMU user 网络均加 `restrict=on`，转发只绑定服务器 127.0.0.1。自建机只转发客户机 TCP 80。各轮串行执行，端口随运行分配，退出后转发失效。宿主机 `ss` 显示 QEMU 正在监听仅能证明转发已创建，客户机监听以 `netstat -lntup` 为准。

## 逐轮故障和处理

### 指定工具

读取了 `emu_boot_probe.py`，从 `~/IotAgentQemu` 用 iotverify Python、解包目录和 `--probe "GET /"` 执行。未改工具或仓库。通过 `IOT_QEMU_ARM` 指向本目录 `arm-harness.py`，保留串口 socket，另记 chardev 日志并限制出网。临时文件、Python/Go 配套缓存均指向任务目录或禁用。

工具识别 `armel / uClibc / bus_mode=none / /usr/sbin/lighttpd`，`boot_s=57.62`，`outcome=BootFail`，`ok=false`。进程退出码为 0，不能据此判断 Web 成功。回环转发为 37473 → 80、55427 → 443、56895 → 8080，客户机地址 192.168.0.1。实际 GET 只发给 37473。见 `boot.json`、`boot.log`、`boot.exit`、`harness-qemu.txt`、`harness-console.log` 和 `harness-stderr.log`。

```text
No configuration available. Try using -f option.
no TCP listener on guest port 80
ConnectionResetError: [Errno 104] Connection reset by peer
```

串口显示工具从 /www 直接执行 /usr/sbin/lighttpd。固件的 /etc/lighttpd.conf 链接到 /tmp/lighttpd.conf，由 service_httpd.sh 调用 Lua 在运行时生成，并用 -f 指定。本轮未完成这条初始化链。

### run1 · 原厂启动脚本

04:55:15 至 04:56:58，PID 1223585，回环 41463。首次自建启动保留原厂 wait。内核、BusyBox、udev、syslog、syseventd 启动，未找到 syscfg 的 MTD 分区，固件自行回退到 /tmp/syscfg.db。多次进程快照均有 wait 和 qrtr-ns，串口一直未到 “Late loading usb drivers”。此时只看到 syseventd 在 [::1]:52367 监听。观察脚本在 native 快照后调用原厂 `service_httpd.sh httpd-start`，Lua 取不到代理配置，输出中途终止。三次 GET 都收到连接重置。

```text
/usr/sbin/qrtr-cfg: failed to configure node id: Operation not supported
lua: /etc/init.d/service_httpd/lighttpd-rainier-conf.lua:113: bad argument #2 to 'format' (string expected, got nil)
(configfile.c.974) source: /etc/lighttpd.conf line: 203 pos: 1 parser failed somehow near here: (EOL)
curl: (56) Recv failure: Connection reset by peer
```

### run2 · 调整 QRTR 并协助启动 Web

04:56:59 至 04:59:43，PID 2193296，回环 58143。在打包时仅将 `/etc/system/wait` 第 336 行的 `/usr/sbin/qrtr-ns` 加上 ` &`，详见 `run2-wait.diff`。解包树和样本保持原文。启动继续到第 358 行 apply_system_defaults、第 384 行注册服务和后续 system-start。该对照支持前台 QRTR 阻塞了初始化的判断。

- 04:58:21 已有 system-status=started，LAN 处于 starting，HTTP 尚未启动。观察脚本再次配置 eth0 地址并显式调用原厂 Web 服务脚本。第一次 GET 在启动阶段被重置。
- 04:58:47 起 lighttpd PID 4763 正在监听，首页和 UI 均为 200，升级页为 401。
- 此前串口再次出现生成配置的消息，04:59:12 的 late 快照中 lighttpd 已无监听，GET 被重置。04:59:41 final 快照中 PID 已变为 6159，三项结果恢复为 200、200、401。符合服务重启期间的短暂中断。此轮有人工触发，不能单独证明 Web 会自启。

### run3 · 验证冷启动后 Web 自行就绪

04:59:44 开始，保留相同的一行 QRTR 调整。对比 `run3-wait.diff` 和 `observer3.sh` 可见，观察脚本只读取状态、记录日志。它没有请求启动 Web、写入默认配置或伪造服务就绪事件。实际配置由原厂 Lua 脚本生成，`/tmp/lighttpd.conf` 大小为 15,358 字节，根路径重写到本地首页。串口中的 `native`、`web`、`late`、`final` 是观察阶段名称。

| 阶段 | 宿主机时间 | 观察结果 |
| --- | --- | --- |
| early | 05:00:26 | syseventd 已监听，服务注册仍在进行 |
| native | 05:01:21 | system 和 LAN 报 started，httpd 仍为 stopped。首次 GET 连接被重置 |
| web | 05:02:00 | 启动约 136 秒后首次采到 200。lighttpd PID 5304，httpd-status=started |
| late | 05:02:33 | 同一 PID，jnap-status=ready，三项 HTTP 结果为 200、200、401 |
| final | 05:02:58 | PID 仍为 5304，系统、LAN 和 HTTP 均报 started，JNAP 报 ready。05:02:59 结束采集 |

三次就绪后采样跨约 58 秒。HTTP 响应头标识 lighttpd/1.4.39，根路径与本地 UI 三次解码后均为相同的 8,414 字节，SHA-256 为 `557331999d33a1bf943943729f648d3597b49f531859fbe44e0ba6acb32bb655`。原始字节数受分块编码影响。原始记录见 `run3/final-root.http`、`run3/final-ui.http` 和 `run3/final-upgrade.http`。就绪是采样观察值，没有精确测量首次可用时刻。

## 客户机最终监听

| 程序 | TCP | UDP | 说明 |
| --- | --- | --- | --- |
| lighttpd | 80、443、8080、10000、11161、52000 | — | IPv4 和 IPv6 通配地址。仅 TCP 80 做了应用层验证 |
| syseventd | 52367 | — | 仅 IPv6 回环 ::1 |
| stunnel | 8081、8082 | — | 仅 127.0.0.1 |
| dnsmasq | 53 | 53、67 | DNS 及 DHCP 监听 |
| zebra | 2601 | — | IPv4 和 IPv6 |
| redirector | 51000 | — | IPv4 |
| nmbd | — | 137、138 | 含 192.168.1.1 绑定 |
| mdnsd | — | 5353、34503 | 本轮快照，后一端口可能变化 |

最终地址为 lo 127.0.0.1 和 eth0 192.168.1.1/24。只转发 HTTP，没有将其他服务暴露到服务器网络。JNAP 的 ready 是固件内部事件值，`/www/JNAP/index.cgi` 是到 `/usr/sbin/jnap` 的链接，没有向它发起操作。

## 兼容性判断和限制

- 建议把首页返回 200 且正文包含 Linksys Smart Wi-Fi 作为本样本 Web 就绪条件。仅根据 QEMU 转发端口存在、init 运行或 system-status=started 判断会过早。观察覆盖 HTTP 请求和响应，无浏览器脚本执行验证。
- 自建环境运行了固件用户空间，内核和网络硬件是替代实现。客户机没有真实的 MTD/UBI syscfg 持久化分区、交换芯片、无线、蓝牙及原板以太网 PHY。材料只有 4.4.60 固件模块，替代内核需要 6.1.0-50-armmp 模块，提供的 virtio 模块可加载，但缺少 bridge 等模块。系统事件报告 LAN started 时，实际 IPv4 路径仍是 eth0，不能说明 br0 或板载网络已经工作。
- 串口可见 `add bridge failed: Package not installed`、`Device "br0" does not exist.`、`SIOCGMIIREG on miireg failed: No such device`、`Scratchpad Read/Write test fail`、`Can't open HCI socket.: Address family not supported by protocol`，以及 iptables 表、Wi-Fi 和设备配置相关错误。板级功能、重启后的配置持久性、HTTPS 握手、JNAP 功能和真实刷写均未验证。未提供认证信息，未上传镜像，未触发升级。401 只表明该路径返回了认证要求。
- 固件的 ARM 程序及尝试初始化闪存的脚本均在无真实磁盘的客户机内运行。原始串口可能含固件生成的配置值，文件按私有权限保留。

## 复现和证据索引

```sh
# 在发起 SSH 的机器上执行。完整重跑会串行执行首轮工具和三次自建启动。
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-22/out/commands.sh'
# 只复现最后一次自动启动
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-22/out/commands.sh --auto-only'
```

- `commands.sh` 按已执行的步骤整理。重跑在 `out/replay-时间-PID/` 创建新证据，避免覆盖本次结果。需沿用服务器现有工具、样本及同版本内核。默认会结束自己启动的 VM 并删除本次创建的 `_work`。完整模式设置 `VERIFY_PACK=1` 可重复执行镜像比对。此次已用留存的打包脚本重建三份镜像并用 cmp 逐字节核对，见 `pack-verify.txt`。
- `run1/`、`run2/`、`run3/` 各自保存 QEMU 命令、串口和内核原始输出、QEMU stderr、宿主机过滤后的 ss、各阶段客户机 netstat、curl 命令和原始响应。前两轮直接共用串口，少数 netstat 段夹有系统消息，第三轮先在客户机汇总再输出。各目录 `milestones.txt` 标注串口行号，`run.json` 标注宿主时间、PID、转发和每次 GET 结果。对应的 `runN.log` 是宿主机控制程序输出。
- `probes.txt` 含命令、时间、原始 stdout、stderr 和退出码。各 `*.http` 仅含 `curl -i --raw` 输出，包括原始分块边界。`*.stderr` 单存错误，连接重置时 HTTP 文件为空。`check_http.py` 离线解码后将长度、标题和正文 SHA-256 写到各轮 `http.tsv`。HTTP 401 时 curl 也可能退出 0，须读状态行。
- 顶层 `console.log`、`netstat.txt`、`host-ss.txt`、`probes.txt`、`qemu-command.txt`、`run.json` 为 run3 的副本。`boot.json` 与 `boot.log` 保留原工具首次失败的原文。QEMU 观察结束后收到控制程序的 SIGTERM 属于正常收尾。最终 `pgrep -a qemu-system` 检查见 `pgrep-final.txt`，其他任务只记 PID 和程序名，未干预。样本校验及清理见 `sha256.before`、`sha256.after`、`hash-check.txt` 和 `cleanup.txt`。
