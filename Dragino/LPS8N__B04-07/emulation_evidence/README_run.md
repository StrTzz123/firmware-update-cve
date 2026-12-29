# B04-07 固件全系统仿真记录

**固件的 OpenWrt 用户空间已完成初始化，原生 uhttpd 可以响应首页请求。** 主记录取自 `04-final/`。来宾启动约 58.13 秒后，原有 S 系列启动脚本已执行至末尾，随后 procd 记录 `- init complete -`。远端回环转发的首页两次均为 200，进入 CGI 入口时收到 401 认证要求。未提交凭据、表单或升级包。

使用清华服务器 `Tsinghua`（`manakaao`，Linux x86_64），所有实验文件在 `~/lab_runs/B04-07/`。主记录的宿主机时间为 2026-12-28 23:22:19 至 23:23:42（UTC+8），运行 83.25 秒。固件自己的 `S15vt_setdate` 会设为 2012-01-01，所以 HTTP Date 和部分 syslog 显示 2012 年。以 `vm.json` 的宿主机时间及串口内核相对秒数为准。

## 主记录与适用范围

| 项目 | 实测结果 | 证据 |
| --- | --- | --- |
| 系统 | PID 1 为 procd，ubusd、rpcd、logd、netifd 正在运行，ubus 查询成功 | [进程](04-final/processes.txt)、[系统信息](04-final/board.txt)、[服务日志](logread.txt) 第 495 行 |
| 网络 | eth0 加入 br-lan，LAN 为 10.130.1.1/24，另有 br-lan:9 备用地址 172.31.255.254/30。eth1 从隔离的 QEMU DHCP 获得 10.0.3.15/24 | [地址](ip.txt)、[LAN](04-final/lan.txt)、[WAN](04-final/wan.txt)、[路由](04-final/routes.txt) |
| 来宾监听 | uhttpd TCP 80，Dropbear TCP 22，dnsmasq TCP/UDP 53。未观察到 TCP 443 或 UDP 67 的监听 | [netstat -lntup](netstat.txt) |
| 临时 UDP 套接字 | 末次快照有 fwd 的 UDP 36706。多次快照中 fwd 和 ntpd 绑定的端口会变化，未将其认定为固定服务端口 | [第二串口](04-final/observer.log) |
| 转发 | 仅 `127.0.0.1:53971 → 10.130.1.1:80`，两个 QEMU 用户网络均为 `restrict=on`。停止 VM 后转发失效 | [实际 QEMU 参数](04-final/qemu.argv) |

| 远端 curl 请求 | HTTP 结果 | 原始响应和解释 |
| --- | --- | --- |
| `GET /` | 200 OK | [root.http](04-final/root.http)，HTML 的 meta refresh 指向 `/home.html` |
| `GET /home.html` | 200 OK | [home.http](04-final/home.http)，meta refresh 指向 `/cgi-bin/home.has` |
| `GET /cgi-bin/home.has` | 401 Authorization Required | [home-cgi.http](04-final/home-cgi.http)，返回 HTTP Basic 认证要求，未继续登录 |
| 约 17 秒后再次 `GET /` | 200 OK | [root-repeat.http](04-final/root-repeat.http)，响应体与首次一致 |

两个跳转由 HTML 触发，均没有 HTTP 3xx。来宾内部对 [127.0.0.1](04-final/loopback.txt) 和 [10.130.1.1](04-final/local_lan.txt) 的首页请求也均为 200。各 `.http` 文件是 `curl -i --raw` 的标准输出，包含头和正文，`.trace` 是原始标准错误。汇总 [probes.txt](probes.txt) 另加了时间、完整命令和分隔符。对 SSH、DNS 仅记录来宾监听状态。

**兼容性边界**　此次验证覆盖系统初始化、Web 静态首页和认证入口。没有验证登录后的操作、持久化写入、实际刷写、重启切换或回滚。运行时根文件系统位于 RAM。Malta 缺少原板的 MTD 分区、SPI、GPIO 及无线硬件，不宜用此结果推断实板升级成功率。

## 样本与解包

- `sample.fw` 为 10,682,372 字节，SHA-256 为 `6d4ab02b6a522e83c745edf8a547c637e8c59d493916820bfc7500a710cf2cea`。uImage 头和内核载荷的 CRC32 均符合头部记录。镜像头标注 MIPS Linux 4.9.109，载荷为 LZMA。系统横幅显示 Dragino-v2 LBT-5.4.1723705773，OpenWrt 18.06-SNAPSHOT r21-f877a43，目标 ar71xx/generic。uImage 和 SquashFS 时间戳为 2018 年，固件横幅显示 2024 年构建，各自保留。
- 在唯一的 `hsqs` 标志处，即 `0x160000`（1,441,792），用 `unsquashfs -o` 解出 SquashFS 4.0，XZ 压缩，报告占用 9,217,522 字节。[layout.txt](layout.txt) 收录镜像文件清单、解包目录清单以及主程序的 `file` 和 `readelf -h`。BusyBox、init、procd、uhttpd 等为 ELF32 大端 MIPS32r2，动态解释器为 `/lib/ld-musl-mips-sf.so.1`。sysupgrade 是脚本，另记录了 upgraded 的 ELF 头。
- [superblock 检查](squashfs.stderr) 报 `xz: error reading stored compressor options from filesystem!`。[解包日志](extract.log) 另报普通用户无法创建字符设备 `dev/console`。逐项对比原始清单，根目录以外的 2,376 个路径只缺该设备。1,813 个普通文件大小、426 个软链接目标和 136 个子目录均相符，见 [check_layout.txt](check_layout.txt)。在 newc 归档内补入 `dev/console` (5,1)、`dev/null` (1,3) 和 `dev/ttyS1` (4,65)，不需要在宿主机上创建设备。

## 探针与逐轮诊断

先阅读 `emu_boot_probe.py`，按指定 PATH 和参数从 `~/IotAgentQemu` 执行。设置了实验目录内的临时目录、缓存和 QEMU 隔离包装器。探针在配置解析阶段就以退出码 1 结束，没有启动 VM，也没有生成自己的 outcome、host_port 或 JSON。原始 [boot.log](boot.log) 的最后一行如下。

```text
ValueError: UCI package name 'http.conf' is not addressable on the uci bus
```

框架把 `/etc/config/` 下的每个文件按 UCI 包名检查，无法接受带点的 `http.conf`。固件的 uhttpd 配置实际引用了这个文件。保留该文件及原始配置，直接用全系统仿真继续。[boot.json](boot.json) 由 `summarize.py` 根据实际日志生成，明确列出了来源和原探针失败，不是探针原生输出。

| 实验 | 远端回环端口 | 观察和处理 |
| --- | --- | --- |
| [01-original](01-original/vm.json) | 55321 | 使用原有两个网卡模块。PID 1 已进入 procd，uhttpd 在 80 监听。eth0 为 DOWN，未建立 br-lan，转发目标无地址。两次 curl 均报 28 超时，零响应字节。见 [IP 快照](01-original/ip.txt)、[curl](01-original/root.trace) 和 [QEMU](01-original/qemu.log)。 |
| [02-bridge](02-bridge/vm.json) | 54205 | 补入网桥和网络模块，br-lan 获得地址。启动日志报 `17 modules could not be probed`，其中 libcrc32c、nf_conntrack 等未加载。末期 /var 消失，/tmp/run/ubus.sock 仍存在，logread、ifstatus 失败。两次转发仍超时。见 [串口](02-bridge/console.log)、[上下文](02-bridge/context.txt) 和 [curl](02-bridge/root.trace)。 |
| [03-full](03-full/vm.json) | 39285 | 补入并预加载 crc32c_generic，启动脚本末尾按条件恢复原有 `/var → tmp`。logread 和 ubus 恢复，首页与认证入口分别为 200 和 401。S99opkg-update 此时早已因缺少 /var/lock 而报错。两项改动同时生效，不能单独归因第二轮的超时。 |
| [04-final](04-final/vm.json) | 53971 | 及时在 S99auto_update 之后、S99fallbackip 之前恢复缺失的 /var 链接，后续能进入包列表获取阶段，外部连接失败。procd 报初始化完成，首页复测通过。 |

## 全系统启动实现

使用 `qemu-system-mips` 10.2.1、Malta、24Kf、TCG、单核、256 MiB RAM 和两张 PCnet 网卡。根文件系统保留固件自身的程序、服务脚本、认证配置和 LAN 设置。QEMU 直接装入服务器已有的 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 和本次生成的 initramfs。未运行原板引导程序及 uImage 内的 4.9.109 板级内核。

1. [内核配置](malta-config.txt) 显示桥接支持为模块。通过 HTTPS 从 [Debian 归档](https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb) 下载 4.19.249-2 的 mips 内核包，仅在工作目录中解包，没有系统安装。使用 `cmp` 校验其中的 vmlinux 与服务器现有文件逐字节一致，mii 和 pcnet32 也一致。包及内核摘要见 [malta-modules.log](malta-modules.log)。
2. [choose_modules.py](choose_modules.py) 选取桥接、网卡和固件启动需要的相关网络模块及其依赖，共打入 [86 个模块](module-files.txt)。实际加载以 [来宾列表](04-final/modules.txt) 为准。[initramfs.py](initramfs.py) 生成 27,904,000 字节的 newc 镜像，宿主机无需 root。
3. [start](start) 以 `rdinit=/lab/start` 运行，预加载 mii、pcnet32、llc、stp、bridge、crc32c_generic，启动只读采集脚本 [observe](observe)，再以 `exec /sbin/init` 交给固件。没有手动启动 uhttpd。第一串口见 [console.log](console.log)，第二串口的多次原始取样见 [observer.log](04-final/observer.log)。各单项文本保留最后一次完整取样，包括串口换行。
4. 额外加入两个 S99 脚本。[rc-var](rc-var) 只在 /var 不存在且 /tmp/run/ubus.sock 存在时，按原镜像还原软链接。[rc-end](rc-end) 在原有脚本之后写入启动时间标记。二者只影响内存中的来宾。串口第 159、163、176、180、198、202、205 行依次记录移交 init、preinit、ubus、procd init、网桥转发、链接恢复和启动脚本末尾。
5. [run_vm.py](run_vm.py) 选择空闲回环端口，保存参数、输出、时间和子进程 PID，依据串口标记执行 curl。在 `finally` 中只终止并回收它启动的 QEMU。每轮原始命令见对应目录的 `qemu.argv` 和 `vm.json`。QEMU 日志里由 Python 发出的 signal 15 为计划内收尾。

## 未解决的限制及依据

- [board.txt](04-final/board.txt) 中机型为 mti,malta，board_name 为 unknown。[logread.txt](logread.txt) 第 236、240、287、343–344 行可见缺少 `/dev/mtd6`、SPI 和 GPIO。无法确认 LoRa、无线或板级读写功能。没有伪造板卡标识或闪存内容。
- 第 414 行起，S99auto_update 读取 /dev/mtd6 失败，随后无法创建 /var/provision.log。原脚本由设备数据构造 /var 下的目标路径，这与 /var 在该阶段消失的现象相符。未独立追踪删除操作，因果关系仍属推断。恢复链接后 ubus、ifstatus、logread 可用，S99opkg-update 不再报锁目录缺失。第 488 行仍报 `Failed to establish connection`。隔离网络未提供外部软件源，本次没有安装更新。
- 第 500 行记录 `iot-http::instance1` 六次退出后进入 crash loop。该服务与管理页的 uhttpd 是两个进程。出厂 [IoT HTTP 开关](iot-switches.txt) 均为 0，启动脚本只在开关打开时选择处理程序。未修改开关，未验证 IoT 上下行。
- uhttpd 配置列出 443，但镜像缺少配置中的证书、密钥和启动脚本查找的两个证书生成工具，见 [environment.txt](environment.txt)。该服务脚本有证书条件判断，本轮未见 443 监听。仅报告实际观察到的服务。

## 复现

从本机执行以下命令，解包和仿真均在服务器进行。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-07/out/commands.sh'
```

[commands.sh](commands.sh) 默认复现指定探针和最终方案。追加 `--all` 可按顺序加入三次中间试验。每次使用新的 `out/replay-*` 输出目录，独占本项目的 `_work/`，已存在时会停止以保留已有工作。首次试验时从 Debian 归档获取依赖。复跑默认从相同地址获取，并比对本次记录的包摘要，也可将远端已有同包的绝对路径传给 `MALTA_DEB`。端口、PID、启动耗时、临时 UDP 端口随运行变化。脚本会在采集结束后停止 VM 并清理临时目录，不保留常驻服务。

### 脚本实测与清理

实际从空工作目录重新执行了默认流程，使用已下载并校验的同一份 Debian 包作本地缓存。见 [脚本运行记录](replay.log) 和 [复跑 JSON](replay-8lNqNvT3/boot.json)。复跑的回环端口是 48743，S99 末尾标记为 53.75 秒，再次记录到 procd 初始化完成，四次 HTTP 结果依次为 200、200、401、200。主记录及复跑的 initramfs SHA-256 均为 `93e8e7864d74ff3ab7aaac0ef86c3476db2e3f0bf9344e99d38addba02884077`。两轮的首页和 home.html 响应体均与从样本直接读取的文件逐字节一致，见 [正文核对](body-checks.txt)。

可在服务器的实验根目录单独复核已有响应，下面的命令不会启动虚拟机。

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B04-07
sha256sum -c out/sample.sha256
python -B out/compare_http.py 04-final replay-8lNqNvT3/04-final
```

[清理记录](cleanup.txt) 列出四次诊断与一次重跑的时间段、PID、退出状态和 `pgrep -a qemu-system` 检查结果。五次运行互不重叠，均已回收。本项目已无 QEMU 残留，其他任务的进程仅记录 PID 和程序名，未做干预。`_work/`、临时内核包和内存镜像已清除。原始样本 SHA-256 复核通过。

