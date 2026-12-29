# B15-04 固件模拟记录

在 Tsinghua（manakaao）上通过 `ssh -o BatchMode=yes Tsinghua` 执行。远端日期 2026-12-28。服务器时间为 UTC+8，`vm.json`、探测时间和来宾时钟使用 UTC。

**结果**　原包只有 Java 应用，无法直接引导原厂系统。自建 ARM Linux 已启动到 HSYCO 数据库初始化和 WSMEASURE 4.0.1 插件加载，后续卡在 `License error: license key not found`。未观察到可用 Web 服务。五轮试验按时间顺序记录在 `runs.json`。

## 样本与入口

- `sample.fw` 为 35,894,293 字节的 ZIP，SHA-256 为 `9d141e244a19c3eebcd9d6ca7870df68428e023fdfe1dbcb35c93a2a19b99b75`。唯一文件是 40,272,830 字节的 `wsmeasure.jar`，SHA-256 为 `e331019367d34a1d3a1f42d08227d8dd6d915fbe39df7619a0c0f77e31aac7d2`。来宾内也计算了 JAR 的散列值。
- 外层解压至 `_work/payload/`。JAR 保持原样，列出了全部 20,843 个条目，并检查了 19,518 个文件的文件头，另提取主类与 Linux 原生库做 `file`、`readelf -h` 检查。内含 15,522 个 Java 类和 `www/` 下 3,248 个文件。未发现 Linux 根目录结构、init、内核或可引导的文件系统映像。
- `wsmeasure.manifest` 写有 `version=4.0.1`。它与运行时日志中的 HSYCO 引擎版本是两个不同字段。`com/hsyco/hsyco.class` 是 Java 8 字节码（major 52）。JAR 和主类均非 ELF。Linux 原生库覆盖 ARM、AArch64、x86、x86-64、ppc64le 等，不能由此认定原设备的 CPU。
- `unzip -tq` 通过。没有标准 `META-INF/MANIFEST.MF`，直接执行 `java -jar wsmeasure.jar` 返回 `Error: Invalid or corrupt jarfile wsmeasure.jar`，退出码 1。显式指定 `java -cp wsmeasure.jar com.hsyco.hsyco` 能进入应用初始化。没有根据启动器的报错判定文件传输损坏。

## 指定探测器

先读取了 `emu_boot_probe.py` 源码。因无真实 rootfs，按要求在 `~/IotAgentQemu` 下以外层实际解出的 `_work/payload` 为 `--rootfs`，指定 `--probe "GET /"`。退出码为 1，`outcome=UnsupportedArch`，`arch=unknown`，`web_daemon` 为空。探测器在创建 VM 前返回，未生成 host_port，也未发送 HTTP 请求。该分支没有写入 `--json` 指定的文件，`boot.json` 是经 JSON 解析校验后从 `boot.log` 原样复制的标准输出。

## 手工全系统模拟

使用服务器已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 及配套模块。选择 ARMv7 以适配已有内核和包内 ARM 硬浮点库。QEMU 10.2.1，virt / Cortex-A15，TCG 双核，1 GiB，ttyAMA0 串口。自制 initramfs 提供 BusyBox、OpenJDK 17.0.19 armhf 和基础库。Debian 12 软件包只在工作目录内下载、校验和解包，未在宿主安装。已验证 Bookworm 归档签名、Packages.xz 和各包 SHA-256。只导入了 Bookworm 归档公钥，签名日志中的其余两个公钥未导入。packages.log 中首次检查本地缓存的缺失信息之后，下载的 24 个包均校验通过，后加的 net-tools 和 libselinux1 分别记录。

每次仅启动一个本任务 VM。无宿主共享目录，网络为受限 user-mode，来宾 `eth0=10.0.2.15/24`、`lo=127.0.0.1`，没有设置默认路由。宿主只在 127.0.0.1 设置四个动态端口，分别转入 80、443、8080、8443。只探测根路径，HTTPS 使用 curl -k 以允许自签名证书。没有提交升级、登录或修改设备状态。

- `first/` 为第一次启动，内核报 PCI 探测错误 -16，virtio-mmio 网卡仍正常。BusyBox netstat 不支持 -p，该轮端口表无效。后续切换 virt,highmem=off，增加应用文件日志和 netstat 回退。
- `no-config/` 为没有附加配置的复测。net-tools 缺 libselinux 时自动回退到 `busybox netstat -lntu`。HSYCO 已启动初始化，日志报告 `Unrecoverable error reading configuration file: java.io.FileNotFoundException: hsyco.ini (No such file or directory)`。进程随后退出，返回码为 0，未观察到监听。原始输出见 `no-config/app.log` 和 `no-config/console.log`。
- `empty-hsyco/` 为补齐 libselinux1 并放入零字节 `hsyco.ini` 的试验。日志依次含 `HSYCO Database started`、`Plugins registration failed` 和 `HSYCO error reading access.ini file`，随后主进程返回 0。9 次 netstat 采样未见监听，数据库初始化不代表网络服务开放。
- `empty-both/` 增加零字节 `access.ini`，没有建立用户。保持原文件名时，程序反复记录 `License error: file hsyco.jar not found`，约每 10 秒一次。Java 进程仍在，未观察到监听。测试窗口结束后由来宾脚本停止。
- 末轮记录位于 `out/` 顶层。根据上述文件名要求，来宾内把应用副本命名为 `hsyco.jar`，以 `java -Xms32m -Xmx320m -XX:ActiveProcessorCount=2 -Djava.awt.headless=true -cp hsyco.jar com.hsyco.hsyco` 运行。`cmp` 与来宾 SHA-256 均确认内容不变，两个空配置仅为仿真输入，未提供设备配置、授权或账号。

## 末轮结果

自建 Linux 和 JVM 正常，Java 进程在探测时仍存活。应用日志记录了 `HSYCO Database started` 和 `WSMEASURE 4.0.1`，随后有 `HSYCO SSH Tunnel Plugin - SSH public key error`，并约每 10 秒重复 `License error: license key not found`。改用应用要求的文件名后未再出现缺少 hsyco.jar 或插件注册失败的报错。当前可确认的阻塞点是授权检查，无法据此断定授权之外的依赖已齐备。没有对授权机制做修改。

末轮来宾使用 `netstat -lntup` 采集 33 次，覆盖应用运行前、启动期间、curl 前后。均未观察到 TCP 监听或 UDP 服务。宿主 `ss` 显示的监听者均为 qemu-system-arm（PID 572033），转发随 VM 退出而关闭。

| 宿主 127.0.0.1 端口 | 来宾 10.0.2.15 端口 | 根路径探测 |
| ---: | ---: | --- |
| 52611 | 80 | HTTP 请求发出，连接被重置，curl 56 |
| 38857 | 443 | TLS 握手失败，Broken pipe，curl 35 |
| 53777 | 8080 | HTTP 请求发出，连接被重置，curl 56 |
| 59177 | 8443 | TLS 握手失败，Broken pipe，curl 35 |

无 HTTP 状态行、响应头或响应体。没有验证到 Web 入口或升级接口。未启动额外静态服务器。要验证原设备启动链和升级流程，仍需要对应的可启动系统环境、原厂配置与有效授权。上述结果仅适用于本次最小来宾环境和观察窗口。

## 复现与核验

从本地执行以下命令。脚本将在服务器创建独立的 `out/replay-时间-PID/`，保留本次日志。脚本会使用同一工作目录，如果它已存在则终止。重放需要服务器的相同内核、工具链及 Debian 镜像网络连接，包版本可能随 bookworm 仓库变化。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-04/out/commands.sh'
```

| 文件 | 内容 |
| --- | --- |
| `layout.txt`、`inventory.txt`、`jar-entries.txt` | 样本结构、读头结果和完整清单 |
| `boot.log`、`boot.exit`、`boot.json` | 原工具输出与退出码 |
| `packages.txt`、`net-tools.txt`、`net-libs.txt`、`guest-build.txt` | 依赖校验值、版本、内核和模块信息 |
| `guest-init.sh`、`mkinitrd.sh`、`run_vm.py`、`qemu.cmd` | 末轮启动脚本与实际展开的 QEMU 参数 |
| `console.log`、`java.log`、`app.log` | 完整串口、JVM 标准输出与错误、应用文件日志的串口摘录。应用写入文件时 java.log 可为空 |
| `netstat.txt`、`ss-host.txt`、`probes.txt` | 来宾 TCP/UDP 监听快照、宿主转发监听、curl 命令与原始输出 |
| `vm.json` | 各轮进程 PID、起止时间、端口对应关系、curl 与 QEMU 返回码 |
| `check.txt`、`sample.after.sha256`、`qemu.before.txt`、`qemu.after.txt` | 样本复核与进程清理依据。服务器上其他任务的 QEMU 未做操作 |

每次测试结束均关机并等待子进程退出。已用 `pgrep -a qemu-system` 和每轮记录核对，清除 `_work/`，复核原样本 SHA-256 一致。

