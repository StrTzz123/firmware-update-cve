# B05-06 固件全系统启动记录

**结论：两次启动都完成了系统初始化，Apache 可以返回初始设置页面。** 原厂内核、内置 initramfs、SquashFS、BusyBox init 和系统服务实际运行在 QEMU 中。首次启动还验证了启动阶段写入根分区的逻辑。未验证 Web 上传、版本迁移、管理登录和音视频采集。板载 FPGA、控制器等硬件功能受限。

## 结果与时间

在 Tsinghua 的 `~/lab_runs/B05-06/` 操作。以下时间按服务器时区 UTC+08:00，日期为 2026-12-29。HTTP 响应使用 GMT，客户机的部分日志使用 EST。主机与客户机的时间戳相差约 1 秒。

| 阶段 | 观察 | 证据 |
| --- | --- | --- |
| 解包 | Epiphan Video Pearl Mini，4.24.7，修订 261110_79698d4。GNU tar 共 7 项，包内 6 项 MD5 校验通过。SquashFS 4.0、zstd、6584 个 inode。unsquashfs 退出码 0 | `layout.txt`、`unpack.log` |
| 指定工具 | 读源码后按要求在 `~/IotAgentQemu` 执行。识别 x86_64、glibc 和 /usr/sbin/httpd。因 supported_by_substrate=false，返回 UnsupportedArch，退出码 1。此时尚未创建 VM，无 host_port 和响应 | `boot.log`、`boot.exit`、`boot.json` |
| 首次启动 | 00:32:17–00:33:12。虚拟盘第二分区初始为空。内置 /init 从启动分区读取 rootfs.sfs、写入 /dev/sda2，删除启动分区的副本，挂载 SquashFS 和 overlay，切换到原厂 init。启动后约 20 秒首次测得 HTTP 302 | `first.log`、`first/console.log` 第 322–332、518 行、`first/http-2.txt` |
| 再次冷启动 | 00:33:21–00:34:10。复用同一虚拟盘，直接挂载 /dev/sda2。约 14 秒时已有 sysinit.done，约 29 秒时首次测得 HTTP 302。最后一次采样时客户机运行约 48.5 秒 | `second.log`、`second/console.log` 第 322–326、472 行、`second/http-3.txt` |
| 关机后读回 | 两轮均从虚拟盘 321 MiB 处读取 174972928 字节，SHA-256 均与原始 rootfs.sfs 一致。启动分区中已无 rootfs.sfs，有系统写入的 default.cf | `first/readback.txt`、`second/readback.txt` |

原工具在不支持架构的分支先打印 JSON 并提前返回，未执行写文件逻辑。已验证 stdout 是有效 JSON，逐字节复制 `boot.log` 为 `boot.json`。自建 QEMU 结果另存于 `full_system.json`。以上用时为定时采样的首次成功时间，服务可能更早就绪。

## 启动方法与适配范围

- 用样本中原始 `linux` 直接引导 Linux 4.19.325，使用它自带的 initramfs，跳过 GRUB。未替换内核、init、Web 程序或原始根镜像。内核、BusyBox、httpd、php-cgi、configdb、afud 和 igb.ko 的 `file` 与 `readelf -h` 结果在 `layout.txt` 末尾。
- QEMU 10.2.1，x86_64，Q35，KVM，2 vCPU，2048 MiB。固件原本按板载 MMC 路径找分区。根据 /init 和 /init.cfg，指定 `console=ttyS0,115200 loglevel=7 BOOTDEV=/dev/sda1 ROOTDEV=/dev/sda2 panic=5`。虚拟 SATA 盘是 _work 内的普通文件，含 320 MiB ext4 启动分区与 256 MiB 根分区。未向客户机连接真实磁盘或宿主目录。
- 按固件 /etc/models.json 中的 PearlMini 配置设置 SMBIOS 主板名和 PCIe 桥。QEMU 的 Intel 82576 位于 00:13.3 下的 03:00.0，匹配固件自带的 igb 模块和 PCI 路径。原厂脚本将其命名为 pcieth0，由 udhcpc 获取地址。
- 临时启动分区额外放入 `boot.cfg`、`observer.sh`。前者透传挂载操作及返回码，在 overlay 成功挂载时启动只读采集脚本，后者在客户机中输出 /proc/uptime、PID 1、网络、挂载、netstat、初始化日志、选定进程和 FPGA 日志末尾。未更改 inittab、网络设置、账户或 HTTP 配置。串口中重复的日志片段来自多次采样。
- 两轮均采用受限用户态网络 `restrict=on,ipv6=off`，仅在服务器 127.0.0.1 上转发。每轮一个 QEMU 进程，结束时由启动器对自己的子进程发送 SIGTERM 并等待回收。两次退出码均为 0。qemu.stderr 中的 signal 15 是采集结束的记录。未执行客户机内的正常关机流程。

## Web 与网络

| 轮次 | 主机回环端口 → 客户机 | 实测 |
| --- | --- | --- |
| 首次 | 51485 → 10.0.2.15:80，57641 → 10.0.2.15:443 | 两次 GET / 均为 HTTP/1.1 302 Found |
| 第二次 | 47777 → 10.0.2.15:80，35007 → 10.0.2.15:443 | 两次 GET / 均为 302。按同源 Location 请求一次 GET /admin/passwords.cgi，HTTP/1.1 200 OK，标题 Reset passwords |

两个 443 转发是 QEMU 预设的主机端口。客户机 netstat 未见 TCP 443 监听，未做 HTTPS 请求。两轮结束后上述主机端口均释放。curl 仅向当轮的 HTTP 回环端口发送 GET，没有登录、提交表单或请求外部地址。根请求的 302 正文另有一条 ErrorDocument 处理提示，完整保留在 `probes.txt` 中。落地页实测可以返回 HTML，未执行页面 JavaScript。

| 客户机接口或绑定 | 端口和进程 |
| --- | --- |
| pcieth0，10.0.2.15/24 和别名 pcieth0:rescue 192.168.255.250/29 | httpd 监听两个 IP 的 TCP 80，也监听 127.0.0.1、127.0.0.2、127.0.0.4 的 TCP 80 |
| 0.0.0.0 | ffserver 监听 TCP 554、555、8000、8001。avahi-daemon 绑定 UDP 5353 和动态端口，首次为 42673，第二次为 46115 |
| 127.0.0.1 | wsms 监听 TCP 325，php-cli 监听 TCP 40000 |

`services.txt` 中可见 afud、dbus-daemon、httpd、ifplugd、udhcpc 等。见到 runsv sshd 监督进程，未见 TCP 22 监听。除 HTTP 外只记录客户机本地监听状态，未验证其他服务的协议功能。

## 限制与原始报错

- `initlog.txt` 中有 `modprobe: can't load module g3-spi-jtag (extra/g3-spi-jtag.ko): No such device` 和 `SUSI error (FFFFFFFF): Cannot initialize SUSI`。在 `hardware.txt` 可见 GPIO 初始化断言失败、`Aborted` 和 `try to reload FPGA: 10`。Q35 未模拟设备专用的 GPIO、JTAG、FPGA 和板控硬件。启动继续完成，采集卡和风扇控制等硬件功能没有验证。
- 另有 CPU 调频路径不存在、重复挂载 sysfs/debugfs 时的 `Device or resource busy`、`ip: RTNETLINK answers: File exists`、USB 接口路径 00:15.0 缺失及 `Missing .pem file in storage`。这些信息未阻断 HTTP。netstat 报 /proc/net/tcp6、udp6 不存在，记录限于 IPv4。
- 已验证启动阶段消费根镜像、写盘、清除临时升级文件和再次启动。此次用的是空白虚拟根分区和同一固件，未覆盖旧版本升级、上传校验、回滚、物理 eMMC 或断电恢复。

## 证据与复现

- `first/`、`second/` 各自保存完整串口 `console.log`、参数 `qemu.argv`、端口 `ports.txt`、主机 `ss-during.txt` 和 `ss-after.txt`、客户机最后一组采样及 curl 原文。目录外的 `first.log`、`second.log` 记录时间、PID、curl 命令和退出结果。
- 顶层 `console.log`、`netstat.txt`、`state.txt`、`initlog.txt`、`services.txt`、`hardware.txt`、`ss.txt` 对应第二轮。`probes.txt` 和 `landing.txt` 是 curl --include --raw 输出，包含响应头和原始正文，后者保留 HTTP 分块编码。对应 .trace 保存 curl 详细输出。
- `sample.sha256`、`verification.txt`、`cleanup.txt` 和 `qemu.before.txt`、`qemu.after.txt` 记录验证及清理。为避免记录其他任务参数，pgrep -a qemu-system 仅保留 PID、程序名和是否属于本任务。已删除 _work，原样本 SHA-256 未变，未终止其他任务。
- `commands.sh` 汇总本次分阶段执行的命令和辅助文件。以下第一条只验证现存结果，第二条会重新构造临时盘，串行执行两次启动，写入新的 out/replay-* 子目录，退出时清理 _work。复现所用端口和 PID 动态分配。顶层报告与 full_system.json 固定对应本次实测。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-06 && bash out/commands.sh verify'
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-06 && bash out/commands.sh run'
```
