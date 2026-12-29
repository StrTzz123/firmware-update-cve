# B05-03 · MAKI Live 6.1.116 全系统仿真

2026-12-28 16:21–16:31 UTC，Tsinghua 远程 Linux。所有固件处理、QEMU 和 curl 都在远端执行。工作目录为 `~/lab_runs/B05-03/`。下文的文件名均相对 `out/`。

**结果为部分启动。** 在 ARM virt 兼容内核上，原厂 BusyBox init、应用启动脚本和部分网络服务能够运行。原厂媒体初始化失败，`appmain` 退出，原厂 Web 服务在五次采样中均未监听 80/443。独立配置固件自带的 lighttpd 后，静态首页和全部五个直接依赖可读取。这个结果仅覆盖静态资源交付，未验证浏览器交互、设备 API、视频或升级流程。全程未上传升级包，也未向物理设备写入数据。

## 运行结果与证据

| 试验 | 实际结果 | 原始证据 |
|---|---|---|
| 指定工具，先于手动启动 | `armhf`，`/usr/sbin/httpd` 是 BusyBox 链接。回环 44591 → 80，`GET /` 返回 HTTP/1.0 404，响应 231 字节，正文 124 字节。工具进程返回 0，JSON 的 `outcome=BootFail`、`ok=false`、`boot_s=52.496`。另有 48205 → 443、46899 → 8080 的转发，未据此认定服务就绪。 | `boot.json`、`boot.log`、`boot.rc`、`helper-qemu.txt`、`helper-ss.txt`、`helper-curl.txt` |
| 固件 4.9.227 Image | 在 virt 上直载，1、4、9 秒三次 QMP 采样均为 `R15=40011470`，串口 0 字节。 | `vendor.cmd`、`vendor.qmp`、`vendor.status`、`vendor-console.log` |
| 原厂内核第二次 | 仅在临时 uImage 头中将装载和入口改为 `0x40008000` 并重算头 CRC，内核内容未改。三次均为 `R15=c0009ad0`，串口 0 字节。两轮都由 QMP 主动结束。 | `aligned.cmd`、`aligned.qmp`、`aligned.status`、`aligned-console.log` |
| 兼容内核与未改的原厂 rcS | 运行到 `srv_upgrade`，反复报告 UBI 不存在，约 14.67 秒请求重启，`-no-reboot` 使 QEMU 退出。未到第一次采样，故无来宾端口记录。 | `stock/console.log` 第 221–241 行，`stock/state.json` |
| 以 RAM 中的文件树提供 /app | 临时 rcS 跳过 `srv_upgrade`、`guide_param`，运行原厂 `/app/shell/start.sh`。部分服务启动。约 20 秒后脚本还报告缺少 `/parameter0/MACAddress`。80/443 均未就绪。 | `rcS.diff`、`ramapp/console.log` 第 516、660 行，`ramapp/netstat.txt` 与 `ramapp/requests.json` |
| 带进程诊断及独立静态服务的最终轮 | 让参数目录使用虚拟网卡 MAC，记录 appmain 退出码。第三次采样后另起静态服务，观察至来宾 uptime 76.80 秒。共 5 次采样，宿主总耗时 81.56 秒。 | `plus/`、`plus-run.log`、`start.diff`、`state.json` |

目标设备树为 `MERCURY6 SSC019A-S01A-S`、`sstar,mercury6`，含专有中断控制器和 UART。原厂 uImage 的装载与入口均为 `0x20008000`。本机 QEMU 10.2.1 的 ARM 板型没有 Mercury6。两次尝试采用 virt 虚拟硬件和其生成的设备树，未运行 IPL 或 U-Boot。PC 采样与空串口表明观察窗口内没有可见启动进展，不能单凭这些证据判定停在某个内核函数。

## 最终轮的服务与端口

`192.168.0.1/24` 为来宾 eth0，MAC 为 `52:54:00:05:03:01`。仅在服务器回环地址转发 Web 端口。下列映射已随实例停止失效。来宾 netstat 用于判断实际监听，宿主 ss 只反映 QEMU 转发端口。未向其他服务发送请求。

| 来宾地址 | 程序与结果 | Tsinghua 回环转发 |
|---|---|---|
| TCP 80 / 443 | 原厂 `/app/bin/httpd 80 443`，采样均无监听。HTTP 和 HTTPS 各四次失败。 | 51347 / 35029 |
| TCP 0.0.0.0:8080 | 独立启动 `/app/bin/lighttpd` 1.4.64，仅提供静态内容 | 38301 |
| TCP 0.0.0.0:12345、12346 | `nopoll-listener`，日志把 12345 标为 WebSocket，未验证协议握手 | 无 |
| TCP [::]:11023 | `telnetd`，由原厂脚本启动，仅记录监听 | 无 |
| UDP 0.0.0.0:52380、52381 | `ViscaOverIp` | 无 |
| UDP 127.0.0.1:59973 | `systemCtrl`，仅来宾回环 | 无 |

**失败链与边界**

1. `stock/console.log` 中有 `ubiattach: can't open '/dev/ubi_ctrl': No such file or directory` 和 `mount: mounting ubi1_0 on /app failed: No such device`。兼容内核配置将 UBI、UBIFS、NAND 模拟器编为模块，服务器所提供的 arm_virt 模块集中没有这些模块。没有仿真实际 NAND 分区、持久参数或升级写入。备份 parameter 卷提取报告 `extract_files Error: No inodes found`，见 `parameter-layout.txt`。
2. `console.log` 第 240 行起出现原厂模块版本 4.9.227 与 6.1.0-50-armmp 不匹配。第 383–393 行记录 `failed to open /dev/mi/sys`、`MI_SYS_Init fail err = 0xffffffff`、`BSP_SysInit fail`，随后 `appmain exit 255`。另有 UART、配置文件、USB、MMC 和时钟节点错误。媒体设备与板级驱动尚未具备。
3. 原厂 `httpd` 在前四次快照为单线程休眠，等待点为 `hrtimer_nanosleep`，仅有标准文件描述符。第五次已不在进程表。第 984 行为 `httpd: UTIL_MSG_ClientSendReqSync[508] send -1 bytes, but 484 bytes need`。现象与主程序退出后进程间通信不可用一致，无法确认具体对端或唯一原因。对 80 的 curl 报 `curl: (56) Recv failure: Connection reset by peer`，443 报 `curl: (35) Send failure: Broken pipe`。与指定工具的 BusyBox 404 分属不同程序。
4. 第三次采样后，用 `static.conf` 在 8080 启动固件自带的 lighttpd。根目录是 `/app/web/www/htdocs`，额外展开 57 个 .gz 资源到内存副本。lighttpd 对 `/var/tmp` 有警告，静态读取成功。两次 `GET /` 均为 200，标题为 birddog，正文 597 字节。首页直接引用的 2 个 JS、2 个 CSS 和 1 个图标也都返回 200。七份响应正文逐字节比对通过，压缩资源与解压后的原件比对。路径、长度和双方 SHA-256 见 `integrity.json`。未配置动态代理或替代 API。

## 解包与启动方法

- 原件 SHA-256 为 `3afb8eefd5afa8f5a92d84679f3d0d86b71eea862441abdc5acfb61f5cad42f5`。ZIP 内选取 `BD_MAKI_Live_FW6.1.116.img`。按 CAKJFQSJ 头和 upgrade.xml 顺序处理 128 字节记录头。下列十进制偏移均相对解出的 IMG。uImage 位于 323052，数据 CRC32 校验通过。gzip 内嵌 newc 位于 5674108，展开 11778048 字节。5558324 的 LZ4 签名后没有有效块，未用于启动。UBI 位于 9937128，454 个 128 KiB PEB，卷 customer 按启动脚本放到 `/app`。
- `layout.txt` 包含 620 个普通文件、401 个符号链接和 68 个目录（含根），以及主要可执行文件的 file、readelf -h、解释器和依赖。ELF32 小端 ARM EABI5 hard-float，解释器为 `/lib/ld-linux-armhf.so.3`。UBI Reader 非 root 提取后给 ELF、带解释器的脚本、.sh 和 .script 补执行权限。清单中的模式是暂存树权限。打包时使用 0:0。没有修改固件二进制。
- 手动兼容轮用 `qemu-system-arm`、TCG、virt、Cortex-A15 双核、768 MiB、Debian `6.1.0-50-armmp`。从 `~/datasets/kernels/arm_virt/` 读取内核、virtio_mmio、failover、net_failover、virtio_net。自建 initramfs 的 `preinit` 设置控制台与网卡，后台采样后 exec 原厂 `/init`。由固件 BusyBox 作为 PID 1 执行 inittab。用户网络设置 `restrict=on`，未传入物理闪存或宿主目录。
- 为符合原厂 start.sh 的内存配置判断，给兼容内核附加 `mma_heap=mma_heap_name0,miu=0,sz=0x8000000`。此项仅供脚本检查，避免其进入重置分支，兼容内核没有实现该硬件内存池。两轮 RAM 启动的 rcS 改动见 `rcS.diff`。最终轮另外在 /parameter0 写入虚拟 MAC，并在启动脚本副本中用 shell 记录 appmain 返回码，见 `start.diff`。这些改动随临时文件清理。

## 日志、复现与清理

- `console.log` 是最终轮完整串口，含内核、原厂应用、5 次来宾采样和部分 syslog 原文。对应的来宾 uptime 为 20.86、30.74、43.42、58.03、76.80 秒。`netstat.txt` 和 `ps.txt` 保留串口标记间的原始字节，`host-ss.txt` 单独记录宿主转发。顶层这些文件为 `plus/` 同名文件的副本。首轮 RAM 采样有并发控制台输出交错，原样保留。
- `requests.json` 保存 curl 命令、时间、退出码和文件名，文件名相对 `plus/`。每个请求的 `*.http`、`*.err` 分别为未改动的标准输出和标准错误。空响应为 0 字节。`probes.txt` 按采样顺序拼接各次根路径请求的输出与报错，大资源单独见 `plus/static-asset-*.http`。工具轮的原始 HTTP 证据另见 `helper-curl.txt`。
- `stock/`、`ramapp/`、`plus/` 各含 qemu.cmd、qemu.stderr、state.json 和 console.log。人工结束时 QEMU 报 signal 15，由本次运行器发出。原始内核的空串口文件亦保留。硬件型号、工具版本、模块校验和、解包记录和命令见 `environment.txt`、`arm-machines.txt`、`images.sha256`、`parts.txt`、`binwalk.txt`、`ubi.txt`、`ramfs.txt`、`startup.txt` 及 `commands.sh` 调用的脚本。
- 本次各轮串行执行。结束时用 `pgrep -a qemu-system` 检查，本任务无残留实例。未操作其他任务的进程。检查记录只保留无关实例的 PID 和程序名，见 `qemu-before.txt`、`qemu-after.txt`、`cleanup.txt`。已删除 `_work/` 并核对原件哈希。
- 原始结果检查与重新运行使用以下两条独立命令。第一条仅读取本次报告及样本，不启动 VM。第二条按顺序重做所有阶段，在 `out/run.XXXXXX/out/` 写入新日志，端口动态分配，退出时清理该轮临时树。脚本已分阶段执行并检查语法，未再用合并入口整轮重跑。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-03/out/commands.sh --check'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-03/out/commands.sh --replay'
```
