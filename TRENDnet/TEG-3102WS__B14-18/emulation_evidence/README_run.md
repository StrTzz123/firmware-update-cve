# B14-18 固件全系统仿真记录

2026-12-28 在 Tsinghua（manakaao，Linux，服务器时间 UTC+08:00）运行。工作目录为 `~/lab_runs/B14-18`，以下文件名均相对 `out/`。

**结论为部分启动。** QEMU Malta 上的 Linux 4.19 和原厂用户空间能启动到 BusyBox init、串口 shell 和 Web 静态页面。原厂内核没有输出启动日志，交换机管理主程序也没有完成初始化。当前结果适合复查 Web 资源分发，无法证明登录、管理 API、升级、写入闪存或重启后的持久化可用。未进行登录、上传或升级。

## 实测结果

| 轮次与证据目录 | 服务器 127.0.0.1 → 来宾 10.0.2.15 | 来宾运行时间与结果 |
| --- | --- | --- |
| 基线，当前目录 | 55013 → 80，47243 → 8000 | 14.68、29.90、50.09 秒采样。两端口首次和末次 GET / 都返回 200。观察后主动退出 |
| 补板型，`board/` | 45021 → 80，57951 → 8000 | 16.23 秒采样时两端口均返回 200。23.38 秒来宾请求重启，QEMU 因 -no-reboot 退出 |
| 复核退出码和页面，`check/` | 37229 → 80，36377 → 8000 | 13.92、29.16、49.44 秒采样。两端口首页均为 200，确认 Mercury.snos 退出码 139 |

每轮均用独立虚拟机，依次运行。端口是当次的临时映射，退出后即失效。QEMU 使用用户态网络 `restrict=on`，仅转发这两个 TCP 端口到服务器回环地址。来宾的 eth0 由附加启动脚本配置为 10.0.2.15/24，lo 为 127.0.0.1。未连接宿主磁盘或真实交换机，也未添加外网默认路由。

* 来宾 `netstat -lntup` 七次采样均看到 uhttpd 监听 TCP 80、8000，Dropbear 监听 TCP 8022，IPv4 和 IPv6 均有记录。8022 未转发或连接。采样未见 443 监听。进程和 Unix 套接字中有 ubusd、`/var/run/ubus.sock`，另见 crond。uhttpd 参数为 `-h /www -u /api -a b -X d`。
* 首页正文 4,058 字节，和原始 `/www/index.html` 逐字节相同。SHA-256 为 `2432815106ef1e6d2b59c0914e803c4a674c60ac263fbb68841138972f3ee43c`。两端口的 `/asset-manifest.json` 均为 200。复核轮在 80 端口请求首页直接引用的两份 JS、两份 CSS、图标及 manifest.json，六份均为 200 且内容与原件相同。未在浏览器执行脚本。
* 复核轮的普通 `GET /api` 返回 `HTTP/1.1 400 Bad Request` 和 `{"error":{"code":-32000,"message":"Object not found"}}`。这只反映对该前缀直接 GET 的结果，无法判断具体管理方法。原始 curl 输出见 `check/t3-80-api.http`。固件中另有 `/www/cgi-bin/data.cgi`，未调用。
* 上述三轮共保存 21 份 curl 输出。20 份为与固件一致的静态响应（含重复请求），1 份为 /api 响应。见 `verification.txt`。HTTP 400 时 curl 也可退出 0，请以响应状态行为准。

## 解包与架构

样本 `sample.fw` 共 20,879,090 字节，SHA-256 为 `b62b697148580fd1e729362982428156ba13d0cecd1d20f66763150dd180e154`。外层 ZIP 含 TEG-3102WS_fw_v1.00.14.imag、版本说明和升级说明。偏移均相对于所在层。

1. 7z 解 ZIP。跳过 .imag 的 64 字节头后得到 tar，其中包括 `image/series_vmlinux.bix` 和 `supportlist.txt`。支持列表中的 TEG-3102WS 对应 930X、0x60520004、rescue。
2. 跳过 .bix 的 64 字节头，以 LZMA 解出 23,735,820 字节内核镜像。完整版本串为 Linux 3.18.24，binwalk 的版本显示有截断。
3. 镜像偏移 4,303,080（0x41A8E8）处的 gzip 流包含 80,947,200 字节 newc CPIO。共 807 项，其中普通文件 463、目录 53、符号链接 196、字符设备 72、块设备 23。宿主检查目录 `_work/rootfs` 跳过 dev/*，QEMU 直接使用含设备节点的完整 CPIO。
4. 主程序 `/bin/Mercury.snos`、BusyBox、uhttpd、ubusd 均为 ELF32 大端 MIPS32r2、o32，使用 `/lib/ld-uClibc.so.0`。入口 `/init → sbin/init`，`/sbin → bin`，最终由 BusyBox 执行 `/etc/inittab` 中的 `::sysinit:/etc/rc`。完整清单和 file、readelf -h、依赖见 `layout.txt`。重复解包比对见 `repack.log`。

## 启动方法与故障定位

**原始探测工具。** 在 `~/IotAgentQemu` 使用指定 Python 和 `--probe "GET /"`。识别为 mipseb、uClibc，返回 `NoWebDaemon`，退出码 1，未启动虚拟机，故无 host_port 或响应。检测器候选有 usr/sbin/uhttpd，未覆盖本样本的 bin/uhttpd。见 `boot-inputs.txt`。工具的提前退出分支只把 JSON 打到 stdout，因此 `boot.json` 由 `boot.log` 原样复制，手工启动结果另存 `malta.json`。

**原厂内核。** 远端服务器的 qemu-system-mips 10.2.1 列出 malta 和 none，没有对应 930X 板型。按 BIX 给出的加载地址 0x80000000 和入口 0x802c4be0 将原始内容封装为 ELF。Malta 的 PROM 区间 0x2000–0x3040 与映射后的内核段重叠，报 `Some ROM regions are overlapping`，见 `vendor-stderr.log`。第二次用 generic loader 直接加载原始字节、设置入口，13 秒内串口为 0 字节，三次 PC 分别为 0x80186f50、0x802c61dc、0x802c61dc，见 `loader-monitor.log`。未确认具体停滞点。两份空的串口文件按实保留。

**Malta 基线。** 使用服务器 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`、24Kf、1 vCPU、256 MiB、PCnet。将匹配内核的 mii.ko、pcnet32.ko 和 `/b14/init` 作为附加 CPIO 拼到原始归档后，再整体 gzip。附加脚本在后台配置网卡和采样，前台 `exec /init`。原厂 init 是 PID 1，原厂 rc 自行启动服务，基线未改 rc 或厂商二进制。串口原文见 `console.log` 144–180 行。

```text
Can't open /dev/mtd1: No such device or address
ubiattach: error!: UBI is not present in the system
rtcore: disagrees about version of symbol module_layout
insmod: can't insert 'drivers/net/switch/rtcore/rtcore.ko': invalid module format
mount: mounting ubi0:rootfs on /mnt/data/iss_config/ failed: No such device
NP_BOARD [SnBoardMagicNumberGet(3505)]: Fail
Segmentation fault
```

原厂 rtcore.ko 的 vermagic 是 3.18.24，与 4.19 Malta 不兼容，且所选机器没有真实交换芯片和相应的板载 MTD/UBI 分区。原厂 rc 在虚拟机中尝试的闪存恢复也报无设备。另见 `Cloud_agent_loop.sh: not found`。复核轮仅给来宾内存里的 rc 末尾追加前台命令退出码记录，`check/console.log` 177–181 行显示 `Mercury.snos exit=139`。板型读取失败在段错误前出现，未进一步推定具体崩溃原因。

**板型对照。** 仅在这一轮用来宾内存文件模拟 mtd1、mtd2。原厂 fw_printenv 报 `Cannot get MTD information: Inappropriate ioctl for device`，于是用临时脚本对 magic_number、rescue_flag 两项查询返回支持列表中的值，其余调用转交原工具。按型号选择的 iss.conf 与固件 `iss_0x60520004.conf` 校验值相同。进程快照可见 Mercury.snos。串口记录了以下初始化错误和重启，见 `board/console.log` 180–186、484–485 行。补入板型信息仍无法完成交换机初始化。

```text
[2][] !rtkErr: unit 0 ioal_init fail
ERROR[NP] - CfaNpInit returned failure
Task Init Failed for <CFA>
Requesting system reboot
[   23.384742] reboot: Restarting system
```

## 复现与文件索引

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-18/out/commands.sh'
```

加 `--baseline` 只做解包、原始工具和 Malta 基线。默认按上文顺序执行各轮，输出到新的 `out/replay-时间-PID/`，端口由系统分配。脚本仅适用于本样本，会校验样本哈希。如已有 `_work/` 会直接拒绝复用。正常结束时回收自身虚拟机并删除本轮临时目录。保留同目录的脚本和 `sample.sha256` 供复跑。

| 文件 | 用途 |
| --- | --- |
| `commands.sh`、`extract.sh`、`inputs.sh`、`vendor.py` | 总入口、解包、环境和启动依据、原厂内核两种装载方式 |
| `pack.sh`、`guest-init.sh`、`boot-malta.py`、`board.sh`、`guest-board.sh`、`check.sh` | 生成 initramfs、启动 QEMU、采样、板型对照和复核 |
| `malta.txt`、`qemu.cmd`、`run.log`、`malta.json` | 内核与模块校验值、实际命令、时间、PID、端口及 HTTP 结果 |
| `console.log`、`qemu.stderr.log`、`monitor.log` | 原始串口（含内核及用户空间）、QEMU 错误、监视器记录 |
| `netstat.txt`、`ifconfig.txt`、`processes.txt`、`sockets.txt`、`ss-host.txt` | 来宾各次采样的原文和宿主回环转发监听记录 |
| `probes.txt`、`t*.http`、`t*.err` | GET / 和 API 的命令及输出汇总、每次 curl -i 的独立标准输出和标准错误。静态资源单独保存。curl 会对分块传输解码 |
| `board/`、`check/` | 分轮保存同名日志、来宾脚本和响应。顶层对应基线 |
| `verify.py`、`verification.txt` | 清理前核对每次监听、响应状态、长度、正文及样本文件 |

## 复跑与收尾核对

已用 `commands.sh --baseline` 从样本重新解包并跑完一轮，见 `replay.log` 和 `replay-20261228T181303-1422987/`。本次回环映射为 58801 → 80、42325 → 8000，三次监听采样正常，六份 HTTP 响应均与固件内容一致。这轮独立复跑未计入上表的三轮统计。

`cleanup.log` 记录了最终检查。样本 SHA-256 通过，`_work/` 不存在，六个本任务启动的 QEMU 进程均已退出，八个转发端口均无监听。`qemu.before` 和 `qemu.after` 保存 pgrep 结果的 PID 与程序名，省略其他任务的参数。未终止其他任务的进程。可在 `out/` 运行 `sha256sum -c SHA256SUMS` 检查本次归档。
