# B06-26 固件全系统仿真记录

**部分启动成功，能重复取得原厂 HTTPS 登录页。** 服务器 Tsinghua 上的 QEMU 启动了通用 Malta 内核、固件自带的 BusyBox init 和 RunOS 启动脚本，串口显示 `Switch login:`。默认流程没有自动启动 Web。补充易失性配置存储、实验用 TLS 文件，并在来宾内单独启动原厂 `/runos/bin/httpd -d` 后，两次冷启动均取得根页和登录页。交换芯片服务、真实闪存与设备升级流程尚未验证。没有登录、提交表单、上传固件或执行升级。

运行于远端 `~/lab_runs/B06-26/`。以下相对路径以 `out/` 为准。服务器记录时间为 2026-12-29 01:54–02:05（UTC+08:00，解包与仿真阶段）。来宾启动脚本把时间调到 1971 年，故 HTTP 的 `Date` 不能用于给实验排序。主机时间见各轮 `run.json`，来宾快照使用 `/proc/uptime`。

## Web 与端口

下表取自 `boardweb/`。QEMU 只在服务器的 127.0.0.1 建立转发，用户网络配置为 `restrict=on`。所有转发均已随虚拟机退出而关闭。

| 来宾 | 本轮服务器回环端口 | 实测结果 |
|---|---:|---|
| 192.168.1.1 TCP 443 | 50491 | `netstat` 显示 `:::443 LISTEN`，经 IPv4 访问成功。TLS 1.2，curl 完成证书校验 |
| 192.168.1.1 TCP 80 | 39821 | 来宾无监听。HTTP `GET /` 收到连接重置，curl 退出码 56，响应 0 字节 |
| 0.0.0.0 UDP 161 | 无转发 | 仅早期快照有 `snmp`，到第二次快照已消失。未发送 SNMP 请求 |

| 请求 | 状态行 | 含头字节数 | 正文字节数 | 原始响应 |
|---|---|---:|---:|---|
| HTTPS `GET /` | `HTTP/1.0 200 OK` | 206 | 91 | [probes.txt](probes.txt) |
| HTTPS `GET /login.html?error_status=0` | `HTTP/1.0 200 OK` | 12,901 | 12,677 | [login-response.txt](login-response.txt) |

根页正文使用 `top.location.href='login.html?error_status=0'`，因此按页面给出的相对路径再次 GET。没有收到 HTTP 3xx。请求使用 `Host: 192.168.1.1`。登录页正文与解包出的静态模板并不完全相同，两次启动返回的登录页正文逐字节一致。只验证了 HTTP 响应，没有在浏览器里执行页面脚本或检查登录后的管理功能。

- `eth0` 由 PCnet 提供，地址为 `192.168.1.1/24`，`lo` 为 `127.0.0.1/8`。主机 `ss` 中两个 LISTEN 均归 QEMU，实际服务以客体 `netstat` 和请求结果为准。
- [observer.log](observer.log) 第 63–85 行记录来宾 9.46 秒时 `snmp` PID 151 的 socket inode 7499 与 UDP 161 对应。17.25 秒时已无 TCP/UDP 监听。第 175 行标记补启 httpd，26.52 秒时 PID 194 的 socket inode 7740 对应 TCP 443。32.96 秒时再次看到 `httpd` 和 443。末次还观察到 `msger`、`vlog`、`sntp`、`syslogd`、`klogd` 和 getty。进程存在不能证明所有功能可用。
- [netstat-all.txt](netstat-all.txt) 按四个时间点汇总。`netstat.txt` 是发请求前最后一组输出。`console.log`、`observer.log`、`host-ss.txt` 为组合轮原件的逐字节副本。`curl.log` 和 `curl-login.log` 保存 HTTPS 交互，`curl-http80.log` 和 `http80.txt` 保存 HTTP 失败信息与空标准输出。

## 样本和启动方式

1. `sample.fw` 长 7,070,068 字节，SHA-256 为 `6347679d09330e7f8ef6f9bd7dee7504cdf0f989680da301bcffba511c3348d7`。uImage 名称 `S2100_4GP_2F_V1`，头与数据 CRC32 均通过。外层 LZMA 始于文件偏移 `0x40`，展开得到 9,453,672 字节。内层 LZMA 在展开后的内核偏移 `0x38c0d8`，解得 30,849,536 字节的 newc CPIO，共 712 个条目。
2. [layout.txt](layout.txt) 包括文件清单、链接、主要 ELF 的 `file`、`readelf -h` 和依赖。原厂内核版本字符串为 Linux 3.18.24，见 `header.txt`。BusyBox、`runos_init`、`mono`、`httpd` 都是 MIPS32r2 大端 O32，解释器为 `/lib/ld-uClibc.so.0`，`runos_upgrade` 为静态链接。`cpio-list.txt` 记录归档原始属性。`binwalk*.txt` 保留扫描原文。
3. 先阅读 `emu_boot_probe.py`，在 `~/IotAgentQemu` 按指定命令运行。识别为 `mipseb`、uClibc，`outcome=NoWebDaemon`，退出码 1。工具候选路径未包括 `/runos/bin/httpd`。此分支在启动 VM 前返回，没有 `host_port` 或请求结果，也不会写 `--json`。验证标准输出为合法 JSON 后，将 `boot.log` 原样复制为 `boot.json`。见 `boot.exit`、`boot.json.source` 和 `first.sh`。
4. 服务器安装的 `qemu-system-mips -machine help` 仅列出 `malta` 和 `none`，见 `machines.txt`。选用 QEMU 10.2.1、TCG、Malta、24Kf、256 MiB，搭配 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 和匹配的 `mii.ko`、`pcnet32.ko`。没有启动原厂 Realtek 3.18.24 内核。`build.py` 在原始 CPIO 副本后附加来宾文件，未改样本。`/lab/init` 挂载 devtmpfs、加载网卡、启动串口记录，再 `exec /sbin/init`，由固件执行 `/etc/inittab`、`/etc/init.d/rcS`、`/etc/rc`、`/sbin/startup.sh`、`runos_init`、`msger` 和 `ros start`。
5. `lab-tls.sh` 在 `_work/` 临时生成 127.0.0.1 测试证书、密钥和 2048 位标准 DH 参数。仅在仿真副本中覆盖服务所用的 `server.crt`、`server.key` 并提供 `dh1024.pem`。最后一个是固件读取的固定文件名，参数实际为 ffdhe2048，见 `lab-tls.txt`。curl 用 `--cacert` 显式信任本轮证书，未关闭证书验证。原厂 TLS 配置下的握手失败仍保留在 `direct/curl-tls.log`。
6. `board-build.sh` 用 clang 和 LLD 构建大端 MIPS 软浮点的 RAM 存储适配库。`board` 和 `boardweb` 在来宾内用它提供 `libshared.so` 的部分 NVRAM API，其余依赖交给原库的未改动副本 `libshared-vendor.so`。值由固件自己写入来宾 `/lab/kv`，没有预置设备配置。提交仅在当次 VM 内有效，不能还原真实 NVRAM、Factory 分区、持久性及硬件行为。`boardweb-observe.sh` 在第二次采样仍未看到 httpd 时才补启。

## 逐轮对照与未解决问题

| 目录 | 与原厂用户空间的差异 | 结果 |
|---|---|---|
| `vendor/` | 只补通用内核、网卡和串口采集 | 到串口登录，缺 `/dev/nvram`，vtysh 退出，三次未见 Internet 监听。BusyBox 不支持 `netstat -p`，自动回退到 `-lntu` |
| `direct/` | 另启原厂 httpd，保留固件 TLS 配置 | TCP 443 出现。curl 退出码 35，`SSL routines::dh key too small` |
| `labtls/` | 在 direct 上使用实验用 TLS 文件 | 经 46781 转发访问 HTTPS 根页，200 |
| `ram/`、`ramapi/` | 尝试用 LD_PRELOAD 提供内存存储，未手动拉起 Web | 仍见缺失设备错误，未得到有效的模块列表，未证实加载生效 |
| `board/` | 改用有原库依赖的兼容库，保持原厂启动顺序 | RunOS 开始逐项启动，短暂观察到 UDP 161，未自动启动 Web |
| `boardweb/` | 在 board 上补启原厂 httpd | 两个 HTTPS GET 均为 200，发请求后 443 仍在 |
| `replay-JmHciN4O/` | 清空工作目录后以 `commands.sh` 默认模式复跑 | 服务器 34747 → 来宾 443，两个响应正文与组合轮逐字节一致。54565 → 80 仍重置，UDP 161 仍仅短暂出现 |

[console.log](console.log) 第 159–166、185–188 行给出了硬件相关错误。以下为原文节选。

```text
rtcore: disagrees about version of symbol module_layout
insmod: can't insert 'drivers/net/switch/rtcore/rtcore.ko': invalid module format
insmod: can't insert '/lib/modules/hsl.ko': invalid module format
insmod: can't insert '/lib/modules/sm.ko': invalid module format
mount: mounting /dev/mtdblock6 on /mnt failed: No such device
cat: can't open '/proc/switch/mac': No such file or directory
flash_mtd_read: failed to open MTD partition Factory
```

3.18.24 的交换驱动和 4.19 的模块接口不匹配，Malta 也未提供对应的交换芯片和闪存布局。启用内存存储后，首次采样看到 88 个存储条目和含 17 项的 `runos_modules` 列表，但 `mono`、`zebra`、`poe` 等报告 `Aborted`，多个模块报 `Segmentation fault`，随后出现 `uclient_connect: sync connect failed`。具体到各进程的退出原因尚未逐一证实。日志能证明自动启动流程仍不完整，无法据此确认硬件功能或固件升级兼容性。

## 复现与原始文件

从本地执行以下第一条命令可复跑 Web 验证。第二条按顺序重做全部七轮实验。每次都先走指定工具，再按所选模式运行，自动创建独立的 `out/replay-*` 目录。需要保留本目录中的辅助脚本和 C 源码。使用过程中若已存在 `_work`，脚本会退出以免覆盖。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-26/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-26/out/commands.sh all'
```

- 每轮的 `run.log` 有展开后的 QEMU 和 curl 命令，`run.json` 有 PID、时间、映射和退出状态。`qemu.log` 是 QEMU 标准输出和错误，`console.log` 是 ttyS0，`observer.log` 是 ttyS1，内含进程、网络快照、原始 socket 表和 dmesg。
- 各轮子目录内 `probes.txt` 为明文 80 的标准输出，`probes-tls.txt` 为 443 根页，`probes-tls-login.txt` 为登录页。顶层 `probes.txt` 单独保留成功的 HTTPS 根页以便查阅。所有 curl 标准错误均独立保存。
- [summary.json](summary.json) 汇总前七轮，复跑结果见 [复跑摘要](replay-JmHciN4O/summary.json)。[verified.txt](verified.txt) 记录输入校验、八次 VM 时间无重叠、两次响应正文哈希和最终进程检查。`versions.txt` 与 `inputs.sha256` 列出工具版本和输入哈希。
- 各轮均由启动脚本终止并回收自己的 QEMU 子进程。`cleanup.txt` 和 `replay-JmHciN4O/cleanup.txt` 记录 `pgrep -a qemu-system` 的本任务筛选结果，未操作其他任务的 VM。`_work/`、临时证书密钥和仿真镜像均已删除，`sample.fw` 校验通过。
