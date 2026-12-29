# B11-21 固件 QEMU 启动记录

**结论是部分启动成功。** ARM 虚拟机执行了最新版固件自己的 BusyBox init、启动脚本、Mongoose 5.4 和 daemon。两次访问首页均得到 HTTP 200，响应正文与解包出的文件完全一致。设备管理、业务核心和本机图形界面进程退出，整机功能尚不具备。此次仅请求 `GET /`，没有登录、调用动态接口、上传固件或执行升级。

运行地点为 SSH 别名 `Tsinghua` 对应的 Linux 主机 `manakaao`，工作目录为 `~/lab_runs/B11-21/`。日期为 2026-12-28，服务器日志使用 UTC+08:00，HTTP Date 为 GMT。所有下述宿主端口都属于测试当时的临时回环转发，虚拟机结束后端口已释放。

## 本次结果

| 阶段 | 宿主机 127.0.0.1 端口 | 观察结果 | 原始证据 |
| --- | --- | --- | --- |
| 指定探测工具 | 36729 → TCP 80 | 工具报告 BootFail，内置探测与独立 curl 都返回 HTTP/1.0 404，原始响应 231 字节 | [boot.json](boot.json)、[boot.log](boot.log)、[串口](harness-console.log)、[curl](harness-curl.raw) |
| stock，原始用户态启动脚本 | 45197 → TCP 80 | init 已启动，两次快照都停在 iptables 命令，来宾无 TCP 监听，curl 两次超时 | [串口](stock/console.log)、[进程](stock/state.txt)、[探测](stock/probes.txt) |
| ports，兼容缺失模块和端口配置 | 37315 → TCP 80 | 来宾 Mongoose 已监听，但转发网卡与目标地址不对应，curl 两次超时 | [串口](ports/console.log)、[网卡](ports/state.txt)、[监听](ports/netstat.txt)、[探测](ports/probes.txt) |
| final，纠正网卡顺序 | 35681 → 192.168.0.13:80 | 19:31:20 和 19:31:35 两次 HTTP/1.1 200 OK，每次原始响应 11,659 字节，正文 11,349 字节 | [结果](result.json)、[第一次](final/get1.raw)、[第二次](final/get2.raw)、[校验](verification.txt) |

### 确认服务和接口

- [串口](console.log) 第 196–209 行记录进入固件 init、执行 `/sbin/rc boot`。第 282–300 行显示应用启动及 `EQUIPMENT_TEST_READY`，该标记由 `initme.sh` 写入，只能说明脚本到达对应位置。第 661 行记录 `Mongoose web server v.5.4 serving [/program/www] on port 80`。
- [来宾状态](state.txt) 在开机约 22.13 秒及 37.13 秒取样。两次都看到 PID 1 为 init、584 为 `/program/bin/mongoose`、586 为 `/program/bin/daemon`。另有 klogd 和 uvshell。eth0 为 192.168.0.13/24，eth1 为 192.168.1.13/24，lo 为 127.0.0.1。
- [来宾 netstat 与内核套接字表](netstat.txt) 显示 TCP `[::]:80` 监听，inode 13152 对应 Mongoose 的 fd 5。IPv4 回环转发实测可用。UDP `0.0.0.0:7788` 的 inode 10850 对应 daemon 的 fd 5，未转发也未探测其应用层用途。另有 Mongoose 在回环地址上配对的已连接 UDP 套接字。未见 TCP 443、8080 监听。
- 宿主机 [ss](host-ss.txt) 只筛选本次 QEMU PID。来宾 [进程与 fd](state.txt) 和 [netstat](netstat.txt) 都从串口原样截取，归属由 `check.py` 交叉检查。每轮 `get*.raw` 为 curl 标准输出，保留 HTTP 头和正文，`get*.stderr` 保存请求、连接过程和错误。[probes.txt](probes.txt) 将命令及两路输出合并展示。
- `GET /` 的正文逐字节等于 `/program/www/index.html`，SHA-256 为 `2ee5befc9d317c9065a9ae1ed5173f7b42f63e255fd80fc98e375f4f15dd0058`。固件启动配置写有 CGI 程序 `/program/www/cgi-bin/main-cgi` 和 `/LAPI*` 重写规则，未实测它们，也未验证浏览器脚本、视频、登录或升级流程。

## 解包与架构

1. `sample.fw` 是 64,017,455 字节的 ZIP。两份内层 ZIP 各含 Program.bin 和 md5.txt，解出的 Program.bin 均与包内 MD5 一致。启动选取 Latest version 的 B3211.31.46.211227。Transition Version 的 B3211.28.62.211206 只做解包和布局对照。
2. `Program.bin` 的组件表从 0x800 起，包含 ARM uImage、program.img、activex.img、update 等。最新版 program.img 在十进制偏移 3094646。直接从 binwalk 报告的 3115766 解 SquashFS 出现 `FATAL ERROR: File system corrupted  - Bad xattr_ids count in super block`，见 [unpack.log](unpack.log)。原因是 YAFFS2 每 2048 字节数据后还有 64 字节 OOB。用 [unpack.py](unpack.py) 按对象与块号重组并检查每个文件长度，得到 27,000,832 字节的 rootfs.fs，再由 unsquashfs 展开。ActiveX 也从独立镜像重组。
3. 最新版展开 2138 个普通文件、156 个目录和 181 个软链接。非特权账户无法在宿主机恢复 SELinux 扩展属性与字符设备，unsquashfs 返回 2，详见 [最新版日志](unsquash-latest.log) 和 [过渡版日志](unsquash-transition.log)。在 newc 中直接编码了来宾 /dev/console 与 /dev/null。没有在宿主机创建特权设备节点。
4. [layout.txt](layout.txt) 收录两版归档、组件、原始 SquashFS 元数据、提取树和主要 ELF 的 file、readelf -h、解释器与依赖。BusyBox、core、mongoose、main-cgi 等均为 32 位小端 ARM EABI5，使用 glibc 和 /lib/ld-linux.so.3。详见 [组件清单](components.txt)、[最新版 binwalk](binwalk-latest.txt)、[过渡版 binwalk](binwalk-transition.txt) 和 [平台记录](platform.txt)。

## 启动方法和限制

- 首先按要求在 `~/IotAgentQemu` 运行 [harness.sh](harness.sh) 中的探测命令，读取 [用法](boot-help.txt)。原探测脚本未改动。通过 `IOT_QEMU_ARM` 让 [包装脚本](qemu-harness.py) 镜像串口并加上 `restrict=on`。实际参数在 [harness-argv.txt](harness-argv.txt)。探测工具进程退出码为 0，但 JSON 业务结果为 BootFail，耗时 51.382 秒，原文为 `no TCP listener on guest port 80`。这个就绪判断与实际收到的 404 有出入。串口第 221 行显示它尝试 `cd /www` 后使用指向 BusyBox 的 `/usr/sbin/httpd`。固件实际站点位于 /program/www。工具还建立了 55393 → 443 和 59675 → 8080 的映射，映射本身不能证明服务已启动。
- 原厂 uImage 为 Linux 3.18.20，设备树标识 HiSilicon HI3536C。服务器的 QEMU 10.2.1 机型表没有该板。自建环境使用 ARM virt、双核 Cortex-A7、512 MiB、TCG、Debian 6.1.0-50-armmp 以及同版本 virtio 模块。直接将内层用户态和 ActiveX 内容装入内存文件系统，跳过原厂 U-Boot、YAFFS2 外层 init 的 loop 挂载和 pivot_root。引导脚本加载网卡和后台记录器后 exec 固件 /sbin/init，由固件执行 rc、initme.sh、driverinit.sh。未接入物理闪存、硬盘或桥接网络。两张虚拟网卡都使用受限 user 网络。详见 [QEMU 参数](final/argv.txt)、[构建器](make_ram.py) 和 [引导脚本](bootstrap.sh)。
- stock 的固件脚本保持原样。两次进程表中同一组 iptables 进程均仍在运行，未到应用启动阶段，详见 stock/console.log 第 372–373、525–526 行。缺少 /sbin/modprobe 和匹配模块是可能原因。此轮网卡也存在顺序问题，因此仅依靠 curl 超时无法判断启动进度。
- ports 和 final 在来宾 initramfs 内加入 [最小模块加载脚本](modprobe.sh)。它对缺失模块返回失败，日志确实记录了 `missing ip_tables`，原机防火墙规则未验证。把 ttyS0 适配为 ttyAMA0，并在 HAL 的 `gszPortCfg` 不可读时保留固件自己的默认值 Http_Port=80、Https_Port=0，另将原本丢弃的日志送至串口。final 还记录了进程退出码。改动只在打包的来宾副本内生效，见 [ports 差异](guest-ports.diff) 和 [final 差异](guest-final.diff)。未替换厂商应用 ELF。
- ports 中接收宿主转发的网卡 MAC 尾号 01 被识别为 eth1，目标 IP 却在 eth0。final 调换 virtio 设备创建次序，确认 MAC 尾号 01 对应 eth0 后，HTTP 请求成功。对照 [ports 参数](ports/argv.txt) 与 [final 参数](final/argv.txt)。

### 整机启动受阻的证据

[console.log](console.log) 第 209–259 行保留底层错误。/dev/mtdblock3 与 /dev/mtdblock6 挂载失败，/var/runtime 为临时目录。plat、hal、comm 等模块的版本与替代内核不兼容，板型、硬件 NVRAM 和媒体内存信息均不可用。相关原文如下。

```text
mount: mounting /dev/mtdblock3 on /var/runtime failed: No such device
hal: version magic '3.18.20 SMP mod_unload ARMv7 p2v8 ' should be '6.1.0-50-armmp SMP mod_unload modversions ARMv7 p2v8 '
insmod: can't insert '/driverfile/hal.ko': invalid module format
FATAL ERROR::Failed to get mmzinfo (hisi_size: M, mmz_addr: )
open file:/dev/hal_nvram fail errno(No such device or address)
Segmentation fault
[MMI] Set MMI_MMIMod_Init failed[100]
```

第 611–661 行记录 boardagent、devmng 退出码均为 209，core、mmi_client 均为 100。缺失板级驱动与设备是主要限制。日志无法把每个退出码或早期段错误精确对应到某个驱动调用。不能据此判断真实硬件存在相同故障。若要验证完整业务和写入升级，仍需要相应板级外设、持久配置、闪存分区和正常运行的业务进程。

## 复现及清理

在清华服务器重新运行最终配置可用以下命令。去掉 `--final-only` 会先执行指定工具，再依次重现 stock、ports 和 final。复现使用新的 `out/replay.XXXXXX/`，不会覆盖本次证据。宿主端口由系统分配。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-21/out/commands.sh --final-only'
```

[commands.sh](commands.sh) 结合 [env.sh](env.sh) 设置环境，将临时文件放在本项目内，按顺序解包、构建、启动、采样、关闭和核对。脚本在完成采样后结束虚拟机，不会保留一个在线服务。[run_arm.py](run_arm.py) 记录实际命令、启动和结束时间、退出状态、curl 结果及关闭后进程检查。各轮 qemu.stderr 中的 SIGTERM 是完成观测后由宿主脚本主动发送的结束信号。原始探测工具自行关闭虚拟机。

已删除第一轮工作树，并从原包实际执行 `commands.sh --final-only`。新 VM 于 19:33:04–19:33:46 运行，回环端口 41213。两次 GET 都得到 200，正文均为相同的 11,349 字节，两个监听端口与四个退出码均再次复现。见 [复现实测](replay.rCaj17/verification.txt) 与 [复现结果](replay.rCaj17/result.json)。完整历史顺序由第一轮逐步执行，整理后的脚本仅以最终配置做了重跑验证。

[cleanup.txt](cleanup.txt) 记录校验及进程检查。只处理本任务启动的进程，其他用户或任务的虚拟机未改动。每次仅运行一台本任务的 VM。样本原始 SHA-256 保存在 [sample.sha256](sample.sha256)，结束时校验一致，临时目录已删除。日志和复现文件校验清单见 [SHA256SUMS](SHA256SUMS)。
