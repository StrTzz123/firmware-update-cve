# SNR-S4350X V707R401C008 全系统仿真记录

**结论：系统能进入多用户模式，交换机主程序未能持续运行，Web 和升级兼容性均未验证。** 原始启动因缺少闪存分区而重启。使用临时存储及隔离网卡后，来宾机达到了 multi-user.target，仍只观察到名称解析端口。
 
实验在 Tsinghua 的 Linux 主机 manakaao 上运行，时间按服务器时区 UTC+08:00 记录。目录为 `~/lab_runs/B14-29/`。来宾机没有可用的硬件时钟，日志出现的 2021 年日期属于来宾时间。各轮以 `*.run` 的服务器时间和内核的开机秒数为准。

## 固件和启动路径

- `sample.fw` 为 107598611 字节的 ZIP。其 SHA-256 保存在 `sample.sha256`，压缩包自带的 MD5 清单中系统镜像和启动 ROM 两项均校验通过。此次从内核直接启动，未执行 boot ROM 或刷写流程。
- `SNR-S4350X-24(48)FC_V707R401C008.img` 的 0x10 处有 FIT，0xe8 处为 gzip 压缩的 ARM64 Image。展开后在偏移 16041460 处找到 gzip 压缩的 newc initramfs，解出 8773 个清单条目。另列出 `/webs.tar` 的 709 个条目。偏移和内核配置可查 `kernel-info.txt`、`kernel.config` 和 `binwalk.txt`。
- `layout.txt` 包含包内文件、原始 cpio 权限和链接、Web 资源清单，以及 `/nos`、`/nos_console`、BusyBox、systemd 的 file 和 readelf -h 结果。主程序由 `/nos.lzma` 解压得到，148320984 字节，ELF64 小端 AArch64，动态解释器为 `/lib/ld-linux-aarch64.so.1`。仅在来宾中运行固件程序。
- `board.txt` 来自镜像中偏移 105481772 的板级 DTB。它描述了 Marvell CN9130、CP SPI NOR、CPLD、I²C 和板载以太网。服务器上这版 QEMU 没有相应的 CN9130 机型。使用 QEMU 10.2.1 的 virt、GICv3、Cortex-A53 × 4、2 GiB RAM、TCG 和 QEMU 生成的设备树。无宿主盘映射，无桥接或外部网络。
- 原厂 Linux 5.4.210 内置 Buildroot 2021.02.1 根文件系统。`/init` 执行 `/sbin/init`，systemd 247 通过 `dcn.service` 调用 `/etc/init.sh start`。单独的 `nos.service` 中 ExecStart 被注释，日志有 `Service has no ExecStart=, ExecStop=, or SuccessAction=. Refusing.`。另有 `/etc/profile.d/dcn.sh` 在延时和文件检查后启动 `/nos`、`/nos_console`，因此不能单凭 unit 报错判定主程序没有运行。启动相关行见 `boot-path.txt`。

## 各轮实测

1. 按要求在 `~/IotAgentQemu` 运行 `emu_boot_probe.py --rootfs …/_work/rootfs --probe "GET /" --json …/out/boot.json`。检测为 aarch64、glibc、bus_mode=none、web_daemon 为空，返回 `UnsupportedArch`，退出码 1。工具在启动 VM 和写 JSON 之前就返回，未分配 host_port，也没有发送 HTTP 请求。`boot.json` 是校验过格式后原样复制的 `boot.log`，仅代表工具结果。
2. `console.log` 为原厂 Image 直启，未追加 initramfs。内核进入 /init，网络服务、名称解析和 collectd 启动。日志第 454–475 行记录 `mount: /mnt/flash: special device /dev/mtdblock3 does not exist.`，间隔约 2 秒重试，最终 `mount /mnt/flash failed 5 times, reboot...`，30.765 秒处重启。QEMU 带 -no-reboot，返回 0 仅表示按预期退出。
3. `observe.log` 仅追加采集服务，通过 ttyAMA1 输出 `guest-observe.log`。保留原挂载逻辑，结果可复现。约 20 秒时 /proc/mtd 只有表头，缺 /dev/mtdblock3、/dev/mmcblk0p1，/nos 和 /webs/index.html 尚未解出。
4. `storage.log` 的外置 cpio 将来宾 /mnt/flash 与 /mnt/mmc 改为独立 tmpfs，略去原始闪存标记读取和 eMMC 初始化。原厂内核、程序及样本不变，差异见 `storage.diff`。原脚本解出 Web 资源和 /nos，加载 mvcpss 等模块，出现 `i2ctransfer: can't open '/dev/i2c/64': No such file or directory` 和 `ifconfig: SIOCSIFADDR: No such device`。/nos 在约 92 秒退出，系统在 98.018 秒打印 Startup finished。观察到服务器计时 133 秒后，由 timeout 收尾，退出码 124。该轮 BusyBox 不支持 ps -w，末轮已改用 ps。
5. `full.log` 和 `guest-full.log` 记录最完整的一轮。保留上述 tmpfs，通过来宾自身的 TUN 驱动提供无外部连接的 TAP 接口 eth1。原启动脚本对其配置了 192.168.12.34/24。systemd 于 84.539 秒报告启动完成，116.28 和 133.21 秒的快照均显示多用户目标 active。约 136.53 秒正常关机。文件名前缀 full 表示这轮配置，设备功能仍不完整。

## 主程序停在哪里

两次使用 tmpfs 都出现同样的错误序列。末轮 `full.log` 中有以下原文，带行号的关键事件另见 `milestones.txt`。

```text
poe uart init fail:-1!
open /dev/mtd1 fail
wdtDogInit failed(0xffffffff)
recv signal 7, tid 557
[   96.611099] audit: type=1701 audit(1612279873.780:2): auid=4294967295 uid=0 gid=0 ses=4294967295 pid=557 comm="nos" exe="/nos" sig=11 res=1
```

同时有 GPIO 中断向量 -22 和 I²C 缺失的记录。末轮进程表中仍有 /nos_console，/nos 已退出。给 eth1 配置地址消除了 SIOCSIFADDR 报错，未消除主程序退出。tmpfs 只提供挂载目录，未重建板级 NOR 分区和交换机外设。这些现象支持硬件环境不匹配的判断，日志无法确定哪个缺失设备直接导致了信号。没有对程序进行修补，也未运行替代 Web 服务。

## 服务、接口和 HTTP

- 采集服务在来宾运行 `netstat -lntup`、`ifconfig -a`、`systemctl`，并记录 /proc/net 的 TCP、UDP 表和来宾 wget 输出。`guest-*.log` 为第二串口的原始数据。`netstat.txt`、`probes.txt` 按轮次汇总，共 8 次快照。所有快照只看到 systemd-resolved 的下列端口。

| 来宾绑定 | 协议 | 用途 |
| --- | --- | --- |
| 127.0.0.53:53 | TCP、UDP | 本地 DNS |
| 0.0.0.0:5355、[::]:5355 | TCP、UDP | LLMNR |

- 末轮还见 lo、sit0 和上述隔离的 eth1。collectd、D-Bus、systemd-networkd 和 telemetry.service 等处于运行状态。netconfd.service 的一次性任务执行完成，netconfServer.service 为 inactive。未观察到 NETCONF 或遥测 TCP/UDP 监听，也未观察到 80 或 443。
- 固件内核未启用 CONFIG_VIRTIO_NET。末轮只在服务器 127.0.0.1:38089 临时接收一次 curl，经私有 UNIX 套接字和 QEMU PCI 串口 ttyS0，把 GET / 转给来宾 127.0.0.1:80。Host 头沿用小工具的 192.168.0.1。38089 属于本机转发器，已关闭。未访问外部地址。
- 来宾收到了 94 字节请求，连接 80 时返回 `ConnectionRefusedError [Errno 111] Connection refused`。curl 得到 `(52) Empty reply from server`，HTTP 响应 0 字节，没有状态码。来宾直接 wget 也都被拒绝。没有确认可用的 Web 接口或升级入口，未执行上传或升级。
- `relay.log` 保存转发器的 ss 记录、实际命令和退出码。`full.request` 为 curl 请求原文，`full.curl.stderr` 为 curl 详细输出，`full.curl.stdout` 为空符合实测结果。

## 复现和清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-29/out/commands.sh'
```

`commands.sh` 汇总了本次分段执行的命令，依赖同目录中的 .sh、.py 和 sample.sha256。复跑结果写入独立的 `out/replay-时间-进程号/`。它会核对样本，拒绝覆盖已有的 _work，顺序执行探测和四轮 QEMU，在退出时检查进程并清理新建的 _work。端口、PID、计时和日志顺序可能变化。

- `environment.txt` 和 `board.txt` 记录版本、产物校验值、QEMU 机型及原板设备树。每轮的 `*.run` 保存启动命令、起止时间和退出码，`*.stderr` 单独记录 QEMU 错误。串口原文保留回车和控制序列。两个差异文件沿用原脚本中文注释的 GB 系列编码，`boot-path.txt` 已转为 UTF-8。
- 原始运行各轮串行，未并行启动本任务的多个 VM。服务器上还有其他任务的 QEMU，检查时按本任务路径和实例名区分，不操作其他进程。最终状态见 `pgrep.txt`、`cleanup.txt`。
- `wait.log` 记录首轮启动前的等待。首次请求 storage 时上一轮仍在退出，非阻塞锁返回 1，无 QEMU 启动或错误文本。待上一轮结束后改用有超时的锁等待，随后正常运行。
- 可在任务目录执行 `bash out/check.sh`，核对本次留存的关键证据和脚本语法。复跑入口由本次各步骤整理而成，未额外完整复跑一遍。
