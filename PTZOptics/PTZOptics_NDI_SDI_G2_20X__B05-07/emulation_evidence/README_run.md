# B05-07 固件全系统仿真记录

在清华服务器 Tsinghua 的 `~/lab_runs/B05-07/` 内完成。服务器日期为 2026-12-29，时区 UTC+8，来宾和 HTTP 日期用 UTC。所有路径相对于本报告所在的 `out/`。

**结论**　通用 ARM 内核可以运行原厂 BusyBox init、rcS、HiLinux 串口控制台和网络。来宾内仅额外创建一个空的 `/home/arm_version_file` 即可让厂商脚本进入正常服务分支，两次观察均有 HTTP 和 HTTPS Digest 认证响应。保留缺省状态启动时，固件走串口升级分支，升级失败，Web 没有启动。原机内核、图像链路和真实升级写入均未验证成功。

## 样本与启动路径

- `sample.fw` 共 25,690,112 字节，SHA-256 为 `25678cabb36c302ec6fcaeb4de7c2fc9ced884478842c2335684d27b2674e454`。启动前记录见 `sample.txt`。
- `binwalk.txt` 显示 0x80000 为 uImage，0x80040 起为长 2,988,416 字节的 ARM zImage，0x380000 起为小端 JFFS2。uImage 的头与数据 CRC32 都匹配。`board.txt` 记录原内核版本、Hi3516A 标识、启动分支、内核和关键程序散列。
- `unpack.py` 按偏移裁切，Jefferson 解包。814 个目录项中跳过一个 D-Bus 运行期套接字，实际得到 813 项。`unpack.log` 有原始输出，`layout.txt` 有完整路径、链接、大小、主 ELF 的 `file`、`readelf -h`、依赖及 CPU 属性，另含 `nvt.tar.bz2` 内的 nvt。BusyBox 为静态链接，主程序 v600_hi3516a、lighttpd、upgrade 等为 ARM ELF32 小端，EABI5 soft-float，解释器为 `/lib/ld-uClibc.so.0`。
- `/sbin/init → /etc/inittab → /etc/init.d/rcS → /home/vhd_start.sh`。后者在没有版本文件时执行 `./upgrade &` 并提前退出。正常分支切换到 `/home/lighttpd/sbin`，执行 `./lighttpd -f ../config/lighttpd.conf`。文档根目录是 `/home/www`，配置引用 `/data/{port,https,onvif}.conf`。未把静态配置文件中出现的端口计作已监听。

## 尝试与证据

| 阶段 | 观察结果 | 原始记录 |
|---|---|---|
| 指定工具 | armel，uClibc，42.885 秒，进程退出码 0，outcome 为 BootFail。工具选中链接到 BusyBox 的 /usr/sbin/httpd。54181 → 80 上 GET / 收到 HTTP/1.0 404，共 231 字节，未通过 readiness | `boot.json`、`boot.log`、`boot.exit` |
| 原厂 zImage | QEMU 10.2.1 的机型表没有 Hi3516A。virt、Cortex-A7、512 MiB、无网卡，尝试原内核早期引导，12 秒串口 0 字节，timeout 退出 124。此轮未接入根文件系统。板级支持差异是可能原因，空日志无法定位停在哪条指令 | `machines.txt`、`native.command`、`native.console.log`、`native.stderr`、`native.exit` |
| 通用内核，缺省根目录 | 启动到 HiLinux。34.21 秒时 upgrade 在运行，尚无 TCP/UDP 监听，curl 连接重置 | `baseline/` |
| 通用内核，预填 Web 配置 | 内存挂载 /data，沿用包内配置和证书，增加空版本文件，保留原厂认证。44967 → 80 和 54267 → 443 均返回 401 | `web/` |
| 重复缺省启动并延长观察 | 三次串口初始化失败。56.34 秒及 88.62 秒时仅 upgrade 监听 TCP 5555 和 UDP 8005、8006。末次 GET / 仍被重置 | `cold/` |
| 仅加空版本文件 | 未预填 /data。47411 → 80，50455 → 443，HTTP、HTTPS 和末次 HTTP 都返回 401，57.77 秒时 Web 和升级服务仍在 | `minimal/`、`replay-test.log` |
| 同一条件复测 | 采集器先缓存每条命令输出，减少并发串口日志混入。此次转发 43613 → 80，36833 → 443 | `replay-20261229-004113-270795/minimal/`、`replay-final.log` |

`web` 组从 `/home/conf_backup` 拷贝 port、https、system、netport、passwd 配置到来宾 tmpfs，从固件自带目录拷贝 server.pem 并建立空 onvif.conf。全程未给 curl 提供用户名或密码。`minimal` 组在空的 /data 上启动，早期有 `awk: /data/system.conf: No such file or directory`，稍后能看到固件自行生成了相关配置。空版本文件只供脚本判断文件是否存在，不能证明板上控制器已经更新。

## 缺省启动的失败位置

`cold/console.log` 第 382 行附近为版本检查，第 633–660 行为自动升级尝试及进入等待状态。样本里自带 `V600_V60_ARM_6.3.76THI.bin`，程序找到了这个文件。原文节选如下。

```text
mount: mounting /dev/mtdblock4 on /data failed: No such device
Cannot access MTD device /dev/mtd0: No such file or directory
DBG_INFO:upgrade.c check_arm[7100] not exise arm_version_file
DBG_INFO:arm_upgrade.c main[0704] uartport:/dev/ttyAMA1
open serial 0
: No such device or address
DBG_ERR:arm_upgrade.c main[0710] uartinit fail!
DBG_ERR:upgrade.c check_arm[7327] ##### arm upgrade failed
DBG_INFO:upgrade.c waiting[6832] waiting connect...
```

这台 virt 只配置了 PL011 控制台。固件脚本能创建 ttyAMA1 的设备节点，来宾中没有对应的串口外设和板载控制器。根文件系统在内存里，未提供原机 MTD 分区。没有向升级端口发送数据，也没有提交升级包。

`web/console.log` 中 mmz.ko 和 wdt.ko 所需的内核版本 3.4.35 与通用内核 6.1.0-50-armmp 不符，均报 `invalid module format`。另有 `Open i2c dev error`、`open vou device error!` 和 `HI_MPI_VO_GetPubAttr0xa00f8010`。内核记录 v600_hi3516a 开始执行，后续 ps 中未见其驻留，未确认退出码。未验证摄像、视频流、认证后的界面或刷写成功。

## 最终复测的接口与监听

报告同目录的 `console.log`、`netstat.txt`、`probes.txt`、`result.json` 和相关原始文件均来自最后一次 minimal 复测。`boot.json` 专属最初的指定工具。`interfaces.txt` 显示 eth0 为 192.168.100.88/24，lo 为 127.0.0.1，未出现 wlan0。来宾启动后 22.20、34.56、56.97 秒的采样见 `netstat.txt`、`finalnet.txt`、`end_net.txt`。结合 `end_ps.txt`，三次观察到下表中的服务。

| 来宾地址 | 协议与端口 | 进程 | 实际验证范围 |
|---|---|---|---|
| 0.0.0.0 | TCP 80、443 | 347/lighttpd | 本机回环 43613、36833 分别转发到来宾 80、443 |
| 0.0.0.0 | TCP 5555，UDP 8005、8006 | 364/upgrade | 来宾内监听及绑定记录，两个 UDP 端口各出现两行 |
| 0.0.0.0 | UDP 6790 | 311/net_command_main | 来宾内绑定记录 |
| 127.0.0.1 | UDP 1260 | 397/nvt | 仅来宾回环，未验证 ONVIF 功能 |

`host-ss.txt` 是清华服务器本机的 QEMU 转发记录。只请求 `GET /`，Host 为来宾 IP，curl 禁用代理。HTTP、HTTPS 和结束前的重复 HTTP 请求各收到 799 字节，状态行均为 `HTTP/1.1 401 Unauthorized`，带 `WWW-Authenticate: Digest`，响应体长度为 347 字节。服务标识为 `lighttpd/1.4.56-devel-lighttpd-1.4.55-341-gd2d5f2`。HTTPS 使用 TLS 1.2，curl 在这次本机兼容性测试中跳过证书验证。结果确认能访问认证入口，尚未登录或验证登录后的页面。

`http.raw`、`https.raw`、`http-final.raw` 是 curl 含响应头的原始标准输出，对应 `*.stderr` 为详细连接记录。`probes.txt` 按顺序汇总命令、两路输出和退出码。`console.log` 保留从内核早期打印至采样结束的完整串口字节。每次运行的 `result.json` 含 PID、主机时间、映射和请求结果。`qemu.stderr` 中末尾 signal 15 为采集器主动结束进程。

## 复现与清理

在本地运行以下命令可复现只加版本标记的实验。每次分配新的本机回环端口，自动采集、停机并删除本次 `_work/`，结果另存到 `out/replay-时间-PID/`。不带参数或用 `all` 可依次重跑指定工具、原内核、baseline、web、cold 和 minimal。`cold` 适于观察缺省升级分支。脚本会拒绝覆盖已经存在的 `_work/`。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-07 && bash out/commands.sh minimal'
```

- `commands.sh` 设置 PATH 和目录，调用 `unpack.py`、`layout.sh`、`board.sh`，全流程再调用 `probe.sh` 和 `native.sh`。原始探针命令在 `~/IotAgentQemu` 下运行，未修改工具和该仓库。
- `pack.py` 生成 newc 内存根文件系统，目录按 0755 设置，tmp 为 1777，归属 root，保留常规文件模式和软链接。补入早期 console、null 节点和匹配通用内核的四个 virtio 网络相关模块。`init.sh` 加载模块，启动 `observe.sh`，随后 exec 原厂 init，未改写 rcS、vhd_start.sh、Web 认证规则或应用二进制。
- `run_vm.py` 用 qemu-system-arm virt、Cortex-A15、TCG、512 MiB 和 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。自建网络用 `restrict=on` 和回环转发，无宿主磁盘共享。具体命令在 `qemu.command`。第一次 minimal 结果位于 `minimal/`，预处理记录位于 `replay-20261229-003955-3725044/`。之后修正了复现目录选择，并改进串口采集，第二次完整复测结果统一在 `replay-20261229-004113-270795/`。
- 本任务的 VM 串行运行。`qemu_before.txt` 和 `qemu_after.txt` 仅保留进程列表前 100 个字符，另用完整 `pgrep -a qemu-system` 结果核对本任务的路径和名称。其他任务的 VM 未做操作。`cleanup.txt`、`sample.after.sha256` 和 `verification.txt` 记录最终检查。
