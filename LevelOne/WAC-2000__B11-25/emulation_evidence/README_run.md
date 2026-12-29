# WAC-2000 V1 固件全系统仿真记录

2026-12-28，在 Tsinghua 的 `~/lab_runs/B11-25/` 运行。下文用服务器 UTC 和来宾开机秒数标记时间。本目录顶层 `console.log`、`result.json` 和 HTTP 文件属于最后一轮。指定工具的首轮结果单独保留在 `boot.json` 和 `boot.log`。

## 启动结论

**使用替代内核并适配板级设备后，厂商用户空间启动到 getty，Web 可用。** 厂商 BusyBox 1.22.1 作为 PID 1，依次执行 `/etc_ro/inittab` 中的 `/etc_ro/rcS` 和 `/sbin/getty 57600 /dev/ttyS1`。最终轮中原有脚本运行 `config-manager`、`systemconf init` 并拉起 lighttpd。采集脚本没有代设 IP 或另起 Web 进程。未登录、上传或刷写固件。

### 本轮 HTTP

在服务器上只经 `127.0.0.1:33209 → 192.168.188.1:80` 验证 HTTP。端口为当次临时分配，关机后失效。请求使用来宾地址作为 Host，禁用代理。每份响应包含 curl 收到的状态行、响应头和正文，标准错误分文件保存。完整参数见 `malta.log`。

| 请求 | 结果 | 原始记录 |
|---|---|---|
| GET / | HTTP 200，1,427 字节 | `probes.txt` |
| GET /desktop/views/login/login.html | HTTP 200，13,595 字节 | `login-page.http` |
| GET /desktop/views/setup/wizard.html | HTTP 200，72,102 字节 | `setup-page.http` |
| POST /cgi-bin/sysinfo | HTTP 200，171 字节 | `homepage-init.http` |

最后一项按首页 onload 的只读请求发送 `opcode=1`。响应标注 `Content-type: text/html`，正文可解析为 JSON，`run_first="0"`、`LANG="en"`。据首页脚本，此值应进入初始设置向导。这里验证到 HTTP 和 CGI，未在浏览器执行完整交互。三个静态页面以原文件逐字节比对，见 `page-checks.txt`。

## 从样本到来宾

- `sample.fw` 为 ZIP，SHA-256 为 `678b8f32e49b82b3a5215e24730a1a136998723932d186559d1724a81ef1dba4`。7z 解得 `WAC-2000-V1-Build20230426144318-EN.ubin` 和 `READ_ME.txt`。UBIN 的 MT7621 头后，0x30 为 uImage，0x70 起为 LZMA。展开得 10,680,832 字节 Linux 3.10.14+ 镜像，其中 0x4e6ec8 起的第二层 LZMA 解出 26,336,768 字节 newc CPIO。
- `layout.txt` 含完整 778 条归档记录、文件类型及 ELF 头。BusyBox、systemconf、lighttpd、parentcgi、sysupgrade 等均为 32 位小端 MIPS32r2，o32，动态加载器为 `/lib/ld-uClibc.so.0`。原始解包输出和组件摘要见 `extract.txt`、`components.sha256`。
- 使用 qemu-system-mipsel 10.2.1，Malta、24Kf、256 MiB、单核 TCG。采用服务器的 Debian `vmlinux-4.19.0-21-4kc-malta` 及匹配的 mii、pcnet32 模块。保留原厂 CPIO，在后面追加独立 newc 段并压缩。引导脚本 `/b11/pre` 准备网卡和串口后 exec 原始 `/init`。没有把宿主磁盘或实体闪存交给来宾。
- 双网卡均采用受限的 QEMU 用户网络。第一张 PCnet 命名为 `br0` 以承接厂商的 LAN 配置，第二张命名为 `eth2`。br0 在这里是一张网卡，没有实现物理交换机和网桥转发。板级适配仅作用于来宾 RAM 中的设备创建脚本。用 64 KiB 合成文件提供两张虚拟网卡的 MAC 数据给 `/dev/mtdblock2`，没有真实出厂分区。最终轮还在来宾 RAM 中去掉 `/bin/checkreset` 的执行位，保留原始 reboot 和厂商初始化程序。

## 各轮观察与失败定位

按实际顺序串行运行，时间、PID 和回环转发端口见 `runs.tsv`。各子目录内的 `console.log` 是对应轮次独立串口记录。

| 轮次和输出 | 观察 |
|---|---|
| 指定工具，`boot.json` | 识别出 mipsel、uClibc、/bin/lighttpd。进程退出码 0，但 outcome 为 BootFail，host_port 39083。来宾 80 无监听，GET / 收到 `ConnectionResetError: [Errno 104] Connection reset by peer`。预设转发 80、443、8080 不代表服务存在。 |
| 0 · `base/` | 原始厂商 init 在缺少板载数据时停留在 checkdev_agent，观察到 TCP 23 telnetd 和 UDP 9000 checkdev_agent。采集后补设 eth2 地址、指定模块目录运行 lighttpd 才得到 HTTP 200。 |
| 1 · `board/` | 初次模拟的 MAC1 仍为全零，现象相同。 |
| 2 · `board2/` | 改善板级数据后运行到 getty。来宾约 25.9 秒请求重启，早于预定采集时间，没有得到 HTTP 和 netstat。本轮日志末尾确认主动重启，未见 kernel panic。 |
| 3 · `early/` | 两张 PCnet，采集时间提前。厂商自行设 IP 和启动服务，页面返回 200，约 26.9 秒再次重启。 |
| 4 · `trace/` | 使用两个不同的 MAC，在执行原 reboot 前记录调用链。固件的 grep 不支持 -E，未能取得进程名。 |
| 5 · `trace2/` | 改用 awk。串口第 778–796 行记录 init → checkreset → sh → reboot，来宾约 31 秒重启。 |
| 6 · 顶层 | 保留两张网卡和合成数据，停用实体复位键监控进程。普通 reboot 保持原样，独立采集最终服务和响应。 |

工具首轮的 `harness-console.log` 第 360–361 行有完整原文。默认模块路径指向编译机目录，实际模块位于 `/etc_ro/lighttpd/lib`。

```text
2026-12-28 11:37:39: (plugin.c.230) dlopen() failed for: /home/libo/work/MtkWiFi/YL_MTK7621/source/user/lighttpd-1.4.50/_Install/lib/mod_indexfile.so File not found
2026-12-28 11:37:39: (server.c.1149) loading plugins finally failed
```

## 最终快照与边界

来宾在 16.54、24.83、52.19、94.37 秒分别留下 NATIVE、READY、MID、FINAL 快照。前三份按 `-native`、`-ready`、`-mid` 命名，末份没有后缀。串口第 160–161 行记录厂商 init 与 rcS，第 563 行启动 getty。三次 GET / 分别在 READY、MID 和 FINAL 之后执行，均返回 200，正文完全一致。复测响应为 `mid.http` 和 `repeat.http`。到最后一次采集时来宾未再次请求重启。随后控制脚本主动停止虚拟机，`qemu.stderr` 中的 signal 15 对应本次收尾。

| 来宾监听 | 进程 | 本轮验证范围 |
|---|---|---|
| TCP 80 | lighttpd 1.4.50 | 本机回环转发，静态页面和首页 CGI |
| TCP 21 | proftpd | 来宾内确认监听 |
| UDP 67、9090 | 两个 udhcpd 进程 | 来宾内确认绑定 |
| UDP 5246 | xc_acd | 来宾内确认绑定 |
| UDP 12200 | aproaming | 来宾内确认绑定 |

`netstat.txt` 是来宾 `netstat -lntup` 原始串口片段。`ps.txt` 可见 configserver、iwevent、crond、getty 等进程。`ifconfig.txt` 记录 br0 为 192.168.188.1/24、br0:1 为 192.168.200.1/23，eth2 已 UP、未分配 IPv4。`host-ss.txt` 记录宿主转发监听。早期配置出现的 23/TCP 与 9000/UDP 未在最终轮出现。

仍有以下硬件差异。

- `mount: mounting /dev/mtdblock4 on /var/dataconfig failed: No such device`。来宾保留在 RAM 中的默认配置，重启不持久。启动脚本尝试擦除 DataConfig，随即出现 `Could not open mtd device: DataConfig`。没有可用的真实 MTD，未验证持久化或升级写入。
- 串口保留 `Mac Address ERROR!!!!!!!!!!!!!!!!!!!!!!!`。模拟地址足以让初始化继续，不能证明板载数据完整。调用链证实重启由 checkreset 发起，没有证明其硬件触发条件。
- `brctl: bridge br0: Package not installed`、`vconfig: ioctl error for add: Package not installed` 和 iptables 表缺失，物理交换、VLAN、NAT 与防火墙行为未验证。原版 mac_trafic 和 hw_nat 模块为 3.10.14+ 构建，与 Malta 4.19 的 version magic 不匹配。
- 结论限于本次约 94 秒的来宾观察窗口。登录、升级、重启后持久性及长期稳定性仍待验证。

## 复现与清理

从客户端执行以下任一命令，默认顺序重跑指定工具与各轮，full 仅重现最终配置。结果写到本目录下独立的 replay 子目录，端口由系统动态分配。脚本仅在 `_work` 不存在时创建它，并在结束时清理本次创建的工作区。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-25/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B11-25/out/commands.sh full'
```

`commands.sh` 调用同目录脚本。首轮已读取 `emu_boot_probe.py` 源码，从 `~/IotAgentQemu` 用 iotverify Python 运行，参数见 `harness.sh`。`harness-qemu` 通过已有环境变量为 QEMU 增加网络限制和串口落盘，实参见 `harness-qemu.cmd`，未改动工具或仓库。`malta/pack.py` 构造临时 initramfs，`malta/pre`、`board-setup` 和 `observe` 在来宾运行，`malta/run.py` 负责宿主进程、计时和 curl。保留首次调试所用的 v1 脚本，便于解释 grep 报错。base 轮输出在完成后从顶层移入子目录。

`pgrep-before.txt`、`pgrep-after.txt` 由 `pgrep -a qemu-system` 生成，其他任务只记 PID 和可执行文件名。按任务路径和已记录的 PID 核对本次进程，不终止其他作业。样本校验和清理结果见 `integrity.txt`。所有原始日志使用远端路径，删除工作区后其中的临时路径仅供复现。
