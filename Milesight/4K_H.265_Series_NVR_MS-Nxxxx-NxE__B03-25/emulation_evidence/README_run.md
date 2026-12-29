# B03-25 固件全系统仿真记录

2026-12-28 在清华服务器 `manakaao` 的 `~/lab_runs/B03-25/` 执行。下文文件路径相对 `out/`，宿主时间为 UTC+8。来宾的时间和时区会在启动途中改变，比较顺序时请使用串口行号、来宾 uptime 和宿主探测时间。

**结论**　QEMU 运行了 AArch64 Linux 和样本原始用户空间，进入 BusyBox 控制台，三个数据分区挂载成功。主程序 `mscore` 在硬件初始化阶段退出，整机未完整启动。单独运行固件原装 Boa 后，两个页面均返回 HTTP 200，正文与固件文件逐字节一致。可以据此复现静态页面加载。没有验证登录、动态 CGI、视频功能或升级流程，也未提交升级请求。

## 各轮结果

| 阶段 | 条件及结果 | 证据 |
|---|---|---|
| 指定探测工具 | 返回码 1，`UnsupportedArch`。没有分配 host_port，也没有发送 HTTP 请求。工具选中的 `/usr/sbin/httpd` 是 BusyBox 链接。 | [boot.log](boot.log) · [boot.json](boot.json) · [帮助](probe-help.txt) |
| 原厂内核 | 从 `ker` 提取 4.19.148 ARM64 Image，在 virt 上直接加载内核和未经叠加的 rootfs cpio，禁用网络。串口 0 字节。复跑时 QMP 从 RESUME 到 guest-reset 约 0.33 秒，`-no-reboot` 使进程退出。 | [启动脚本](vendor.sh) · [QMP](vendor-event.jsonl) · [内核配置](vendor.config) |
| 通用内核，原厂应用自启 | 23:14:01 至 23:15:06。固件运行到 `S90app` 和 `start_app.sh`，Dropbear 监听 22。未提供 p2，`mscore` 报找不到设备后收到信号 11。四次 GET 均被重置。 | [串口](native/console.log) 第 578–586 行 · [进程与网络](native/diagnostics.log) · [探测](native/result.json) |
| 通用内核，增加 p2 并在稍后启动 Boa | 23:15:23 至 23:17:06。增加 16 MiB 空白盘后，`mscore` 走到 I²C 和设备检查，报告失败并退出。随后在没有 TCP 80 监听的情况下，由实验脚本单独启动 Boa。 | [串口](web/console.log) 第 589–610 行 · [诊断串口](web/diagnostics.log) · [探测](web/result.json) |

原工具的提前退出分支仅向标准输出打印 JSON，未写入 `--json` 文件。本次在校验语法后将 `boot.log` 原样复制到 `boot.json`。自建 QEMU 的实际端口和探测结果另见 [result.json](result.json)。原厂内核两次运行的 `vendor.console.log` 和 `vendor-event.console.log` 均保留为空文件。退出码 0 仅表示 QEMU 正常退出。

## Web 和网络实测

最终来宾的 eth0、eth1 分别为 `192.168.5.200/24` 和 `192.168.10.200/24`，取自固件默认网络配置。两张网卡均为 QEMU user 网络，`restrict=on`，宿主仅绑定回环地址。以下是运行期间的映射，结束后已释放。

| 服务或映射 | 实测 |
|---|---|
| Dropbear TCP 22 | 自启，来宾 IPv4 和 IPv6 均监听，未向宿主转发。 |
| Boa TCP 80 | 手动启动前只有 22 在监听。启动后 `netstat` 显示 `:::80`，经 `127.0.0.1:59935` 到来宾 IPv4 的请求成功。 |
| TCP 443 | 宿主 `127.0.0.1:40531` 是 QEMU 预置转发。采样未见来宾 443 监听，未发起 HTTPS 请求。 |
| 其他 | 曾出现 NTP 进程使用的临时 UDP 端口，末次快照已消失。虽执行过 nginx 配置步骤，未观察到 nginx 进程或 8888、8889 监听。 |

启动时前三次请求均记录 `curl: (56) Recv failure: Connection reset by peer`。稍后 `S98web` 调用 `/opt/app/bin/boa -c /etc/boa -d`，使用样本自己的二进制、配置和静态资源。请求头为 `Host: 192.168.5.200`，未跟随跳转。

| 路径 | 宿主时间 | HTTP 响应 | 正文比对 | 原始记录 |
|---|---|---|---|---|
| `GET /` | 23:16:28 | 200 OK | 8,828 字节，与 `webfile/html/home.html` 一致 | [响应](probes.txt) · [curl](probes.trace) |
| `GET /html/index.html` | 23:16:29 | 200 OK | 2,505 字节，与 `webfile/html/index.html` 一致 | [响应](web/65-http-index.txt) · [curl](web/65-http-index.trace) |

[response-check.txt](response-check.txt) 记录去除响应头后的 SHA-256 和字节比较。`native/` 与 `web/` 中各轮的 `*.txt`、`*.trace` 分别保存 curl 的标准输出和详细标准错误，失败时输出为空。顶层 [console.log](console.log)、[diagnostics.log](diagnostics.log)、[netstat.txt](netstat.txt)、[forwarded.txt](forwarded.txt) 对应最后一次通用内核运行。末次来宾快照在 uptime 94.27 秒，完整时间序列保存在第二串口。宿主 `ss` 仅记录本次转发端口。

## 启动条件与阻塞点

- ZIP 中只有 `MSFImage_78.9.0.19-r9`。按镜像头的六个分区项拆出 bld、ker、fs、cmd、jpg、bld2。fs 偏移 `0x45a000`，其中 gzip 流解压为 148,633,600 字节的 GNU tar，流尾有 329 个 0xff 填充字节。根目录归档 2,461 项，附带 Web 压缩包另列 557 项。见 [layout.txt](layout.txt) 的分区、原始权限、文件列表和 ELF 头，以及 [startup.txt](startup.txt) 的启动配置摘录。
- BusyBox、mscore、Boa、nginx、CGI main 及更新程序均为 AArch64 ELF64 小端。原厂内核配置启用 NVT 平台和 NVT 串口，未启用 PL011 和 VirtIO。这解释了 QEMU virt 上的适配困难。没有串口证据能说明触发复位的具体指令或驱动。
- 自建环境为 QEMU 10.2.1、TCG、virt/GICv3、4 个 Cortex-A72、1536 MiB。使用清华镜像站的 [Alpine v3.22 AArch64 netboot](https://mirrors.tuna.tsinghua.edu.cn/alpine/v3.22/releases/aarch64/netboot/) 中的 Linux 6.12.115-0-virt，配套 initramfs 和 modloop 只用于提取驱动。固件原始 GNU tar 重新打包为未压缩 newc，附加实验脚本和模块的独立 cpio。内核以 `rdinit=/init` 运行固件自己的 BusyBox、rcS、S90app 和 start_app.sh，未修改固件二进制。
- [S02virt](S02virt) 加载网卡和块设备驱动，为三个 128 MiB 的 ext4 快照盘建立 `/dev/mmcblk1p8`、`p9`、`p10` 链接。S90app 将它们分别挂载到 `/mnt/nand`、`/mnt/nand2`、`/mnt/nand3`。[observe](observe) 通过 ttyAMA1 定期输出挂载、接口、进程和 `netstat -lntup`。第二轮由 [extra.sh](extra.sh) 添加空白 p2 和 [S98web](S98web)，后者等待 32 秒并检查 80 端口才决定是否启动 Boa。
- 串口报告 `[fs overlay] /proc/mtd not ready`。原厂 4.19.148 模块在通用内核上出现 45 条 `invalid module format`，视频初始化报 `Error: cannot open /dev/nvtmem0 device.`。这些错误没有阻止系统进入控制台。
- 第二轮 p2 是空盘，未包含板卡出厂环境。串口依次出现 `Warning: Bad CRC, using default environment`、`Unable to open i2c bus 2!!!`、`verify_res:-7` 和 `----mscore failed----`。板级 I²C 和设备信息仍缺失，无法从这些日志断言单一根因。没有模拟设备身份或修改程序检查。原厂应用退出后，Boa 成功返回静态 HTML 的结果不足以判定后台就绪。

## 复现与清理

在本地终端调用远端脚本。默认按顺序运行指定工具、原厂内核、两轮通用内核和原厂 QMP 复查。每次回放在 `out/replay.XXXXXXXX/out/` 另存记录，端口动态分配。脚本只清理该次临时目录，不覆盖本报告。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-25/out/commands.sh --check'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-25/out/commands.sh'
```

- [commands.sh](commands.sh) 串联各辅助脚本，原始参数见 [native/qemu.cmd](native/qemu.cmd)、[web/qemu.cmd](web/qemu.cmd) 和 [vendor-event.cmd](vendor-event.cmd)。工具版本见 [environment.txt](environment.txt)。`--check` 只核对原始样本与归档。`--prepare` 重建镜像并运行指定探测工具，跳过自建 QEMU。此次额外验证了准备阶段，见 [replay-check.log](replay-check.log)。完整的各轮运行记录来自首次分步执行。
- 复现需要远端原有的 IotAgentQemu、iotverify 和镜像站。内核和模块未随日志保存。若镜像站更新了文件，脚本会在 [inputs.sha256](inputs.sha256) 校验不符时停止。初次提取模块时 `unsquashfs` 不接受 `-wildcards`，原文见 [unsquashfs-first.log](unsquashfs-first.log)。去掉该选项后提取成功。
- 两轮通用内核按时限由运行脚本发送 SIGTERM 并回收，见各自的 `qemu.log`。每次只运行一台本任务的虚拟机。前后执行 `pgrep -a qemu-system`，仅留 PID、进程名和本任务标识，见 [qemu.before.txt](qemu.before.txt) 与 [qemu.after.txt](qemu.after.txt)。未操作服务器其他任务。[清理记录](cleanup.txt) 和 [端口复查](ports-after.txt) 记录最终状态。
