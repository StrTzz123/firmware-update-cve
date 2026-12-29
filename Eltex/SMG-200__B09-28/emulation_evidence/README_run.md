# B09-28 · Eltex SMG-200 固件启动记录

在 Tsinghua 的 `~/lab_runs/B09-28/` 运行，服务器时间 2026-12-29（UTC+8）。所有服务器操作从 `ssh -o BatchMode=yes Tsinghua` 开始。仿真使用原厂内核、根盘、BusyBox init、原厂安装脚本及 Web 二进制。QEMU 使用 virt 设备树，未仿真整块 Marvell 板卡。

## 结果

**全系统已进入用户态，Web 登录页面可用。板卡相关业务未完整启动。** 原厂配置下，来宾内 GET / 返回 302，GET /login 返回 200。默认网络策略拒绝从虚拟网卡访问。第四轮为隔离测试增加临时 HTTP 例外后，服务器上经 `127.0.0.1:46637 → 192.168.1.2:80` 重复验证成功。该映射随测试结束已关闭。

| 请求 | 实际响应 | 原始证据 |
| --- | --- | --- |
| GET / | HTTP/1.0 302 Redirect，Location 为 `http://192.168.1.2/login`，含头共 368 字节 | [响应原文](run4/curl-53.http) |
| GET /login | HTTP/1.0 200 OK，标题 Login，含头共 4053 字节 | [响应原文](run4/curl-57.http) |

重定向给出的是来宾绝对 URL，服务器测第二个请求时显式使用同一回环端口。此次未登录、未测试升级写入。

## 样本和启动路径

- 外层是 gzip 压缩的 tar，`image/buildinfo` 标明 `BOARD_NAME=smg200`、`SOFTTYPE=sip`、`BUILD=3.20.5.4900`。固件 SHA-256 见 `sample.sha256`。文件树、嵌套归档清单、`file`、`readelf -h` 及动态依赖记录在 `layout.txt`。BusyBox、mgapp、webspp 等均为小端 ELF64 AArch64，解释器为 `/lib/ld-linux-aarch64.so.1`。
- `smg200_initrd` 的 64 字节 U-Boot 头之后是 gzip 压缩的 128 MiB ext2。普通用户通过 debugfs 导出目录供工具识别，`extract.log` 中的 `Operation not permitted while changing ownership` 来自无法还原原始属主。QEMU 直接从 ext2 镜像副本启动，保留原始属主和权限。
- 给定的探测工具在识别根目录阶段退出 1，原文见 `boot.log`。错误为 `ValueError: UCI package name 'cfg.yaml' is not addressable on the uci bus`。工具把配置目录交给 UCI 解析器，尚未启动 VM 或分配端口。该版本支持列表也没有 AArch64。`boot.json` 是根据异常补记的摘要，含来源标识，工具未自行写出 JSON。手工启动结果见各轮的 `run.json`。
- QEMU 10.2.1，TCG，virt，GICv2，Cortex-A72 × 2，1 GiB RAM，原厂 Linux 4.4.52，根设备 `/dev/ram0`。基线在不加应用盘的情况下已进入 `rcS`。因缺少 `/dev/mmcblk0p1..4`，应用无法安装，出现 `can't run '/usr/bin/smg/webspp': No such file or directory`。35 秒观察期结束后由 timeout 停止，退出码 124。详见 `stock.log`。
- 后续以 virtio 块设备模拟 eMMC 分区布局。四个 ext4 分区依次挂在 `/boot`、`/tmp/fs`、`/tmp/fs_upd` 和 `/tmp/disk`，大小为 64、512、512、512 MiB。第二、三分区分别装入 `smg200_fs`、`smg200_fs_upd` 的目录内容。第一、四分区初始为空，故有 `restore: can't found valid configuration` 并使用固件自带配置。未提供出厂数据或现场备份。
- 仅在根盘副本加入 `/lab-init`，将虚拟块设备映射为固件期望的设备名，启动观测任务后 `exec /sbin/init`。PID 1 为原厂 init。`rc.emmc` 挂盘，`rc.params` 执行两个 install，Web 程序和静态文件由固件自行安装。安装日志中的 `Install filesystem-update...` 表示加载随包资源，未提交升级包或执行刷写。对应脚本摘录见 `boot-chain.txt`。

## 启动轮次和网络

| 目录 | 环境与观察结果 |
| --- | --- |
| `run1/` | 单一 virtio-mmio 网卡，127.0.0.1:43843 转发到 192.168.1.2:80。25、50、85、122 秒均为 curl 28，0 字节。来宾已监听。 |
| `run2/` | 单网卡，端口 45921。34、56、86 秒转发探测均超时。来宾内访问回环和 eth0 的本机地址均返回 302。 |
| `run3/` | 两块 virtio-pci 网卡，端口 42879。33、52、73 秒转发探测均超时。来宾本地 GET /login 返回 200，HTML 标题为 Login。 |
| `run4/` | 两块 virtio-pci 网卡，端口 46637。本轮增加下述仅限临时来宾的 HTTP 规则。第 29 秒发出的请求超时。第 53、76、99 秒首页均返回 302，第 57、80 秒登录页均返回 200。 |

网络采用 QEMU user 模式，`restrict=on`，仅把来宾 TCP 80 转发至服务器 127.0.0.1 的单个动态端口。eth0 的 192.168.1.2/24 和默认路由来自固件配置。末两轮的 eth1 接到独立虚拟 hub，未接宿主网络，`qemu.log` 中对应的 warning 符合预期。上述端口仅在各自的观测时段有效。

`run3/icmp-http.txt` 可见虚拟网关 192.168.1.1 发送 SYN，来宾回 ICMP。`run3/counters.txt` 中 SRV_IN 链的 TCP 80 REJECT 计数从 2 增至 3、6，回环流量被接受。仅在来宾中请求其自身 IP 仍走本地路径，无法证明网卡收到了可用的 HTTP 连接。

第四轮保留原厂服务和安装流程。仅在 RAM 中对 eth0 上虚拟网关 192.168.1.1 与来宾 192.168.1.2 TCP 80 之间的请求和回复增加临时例外，继续经过常规 INPUT、OUTPUT 处理。未修改服务器防火墙、其他业务端口或认证逻辑。规则随来宾终止而消失。主机上的 curl 不跟随外部重定向，始终使用同一个回环转发地址和 `Host: 192.168.1.2`。

## 服务与尚未完成的启动环节

| 来宾监听 | 进程及验证范围 |
| --- | --- |
| TCP 80、443 | `webspp`，netstat 显示 `:::80` 和 `:::443`，已验证 IPv4 HTTP。443 只确认监听。 |
| TCP 22、23 | `sshd`、`telnetd`。均未转发或登录。 |
| 回环 TCP、UDP 53 | `dnsmasq`，IPv4 和 IPv6。 |
| 回环 TCP 4369、9944、9977、9978、9979、9980、9983、9984 | `epmd`、`mod_conf`、`cfgmngr`、`swctrl`、`pa_h323`、`pa_ipnet`。另见 `beam.smp` 的动态端口。 |

仅有监听或进程记录的服务未做协议功能验证。原厂内核报 `smg200: board_hw_init: error init gpio` 和 `smg200: failed init h/w`。尽管 rcS 创建了设备节点，sysmon 仍报 `/dev/smg200: Could not open, err: No such device or address (6)`。mgapp 日志直接记录 `app init: unable to initialize hardware` 和 `task init error, abnormal exit`，随后脚本重试。swctrl 持续报告 `ethtool_link_get: ioctl err: 19`。这些证据表明板级功能没有就绪，不能推断通话、交换、持久化、升级或重启后的行为。仿真没有可用的原板 RTC，系统启动时从 1970 调到固件构建日期，HTTP Date 是来宾时间。`run.json` 以服务器时区标注，tcpdump 文本显示 UTC。

## 文件索引与复现

- 顶层 `console.log` 为第四轮原始 PL011 串口，含内核和应用日志。`observations.log` 为独立 hvc0 输出，含 uptime、挂载、网络、进程、应用日志片段和来宾内 curl。按标记摘取的 `netstat.txt`、`ss.txt`、`ps.txt`、`interfaces.txt`、`app.txt` 和 `guest-http.txt` 保留原始换行和终端控制符。
- `probes.txt` 合并服务器 curl 命令、stderr、HTTP 响应及退出码。逐次原始响应头和正文位于 `run4/curl-*.http`，原始诊断位于同名 `.stderr`。0 字节文件是实际超时结果。`host-ss.txt` 仅核对 QEMU 拥有的转发端口，来宾监听见 `netstat.txt`。各轮独立目录保存对应的命令行、PID、运行时间和结果。探测秒数相对于 QEMU 进程启动，非内核时间。
- 在客户端执行 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-28/out/commands.sh'` 可在独立的 `out/replay-*` 中按顺序复现各轮。每次动态选端口。脚本要求 `_work` 不存在，退出时检查本任务 QEMU、删除临时镜像并验证样本摘要。只在来宾镜像内使用 `guest-init*.sh`。本次逐步执行了相应命令并检查脚本语法，未另外完整重跑合并脚本。
- 本轮已清理，见 `cleanup.txt`。可在 out 内执行 `sha256sum -c evidence.sha256` 验证关键原始记录。其他任务的 QEMU 未处理。
