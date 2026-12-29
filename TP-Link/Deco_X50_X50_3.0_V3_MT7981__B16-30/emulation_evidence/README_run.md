# Deco X50 V3 固件全系统仿真记录

**原厂用户空间走完 rc.d，Web 首页可访问。** 在 QEMU ARM64 virt 上使用 Alpine 6.12.115-0-virt 内核和本样本根文件系统。原厂 5.4.124 内核单独试跑时串口没有输出。此结果覆盖来宾内核、原厂 init、procd、ubus 与 Web 服务，未验证真机引导链、无线组网、登录或固件升级。

## 主记录与 Web 验证

末轮 `bridge/` 的关键事件按来宾 uptime 计，原文见 `console.log` 和 `observer.log`。

| 秒 | 观察 |
| ---: | --- |
| 5.98–10.60 | init 报 Console is alive，依次进入 preinit、procd early、ubus、init。 |
| 81.16 | 采样见主 uhttpd 监听 80 与 443，经 eth0 进行第一次 Web 探测。 |
| 91.88 | 内核记录 `S99zzzzboot_don (9804): drop_caches: 3`。固件的 `/etc/rc.d/S99zzzzboot_done` 在这一步之前会创建 `/tmp/dut_bootdone`。 |
| 96.53–96.65 | 已观察到该文件。固件已创建 br-lan 及地址 192.168.68.1/22，但未分配成员。观测脚本在确认启动完成后将额外网卡 eth4 接入空桥，brctl 返回 0，内核记录端口进入 forwarding，br-lan 为 UP。 |
| 97 | `ubus call system info` 返回 uptime、内存和负载。 |

末轮只在清华服务器回环地址转发。映射是运行时的历史记录，关机后不能继续访问。

| 来宾路径 | HTTP | HTTPS |
| --- | --- | --- |
| eth0，测试用 10.0.2.15 | 127.0.0.1:54565 → 80 | 127.0.0.1:50259 → 443 |
| eth4 → br-lan，固件地址 192.168.68.1 | 127.0.0.1:50805 → 80 | 127.0.0.1:44337 → 443 |

**两条路径的 HTTP 和 HTTPS 均返回 200。** 末轮经 eth0 先后测两次，再经 br-lan 测一次，每次分别请求两个路径的 HTTP 和 HTTPS，共 12 份响应，正文逐字节匹配固件文件。所有轮次共发起 34 次 GET，32 次收到 200 且正文匹配。另 2 次为上一轮 `lan/` 误接到 WAN 网桥时的超时，已保留 curl 原文。

请求使用 curl HTTP/1.1、`Host: tplinkdeco.net`，仅执行 GET，HTTPS 使用 `-k` 接受实验环境证书，没有验证证书信任链。`/` 的 272 字节正文使用 HTML meta refresh 指向 `/webpages/index.html`。第二个路径由 curl 单独请求，正文 1688 字节。检查的是入口页可达性及内容，未执行浏览器 JavaScript、提交表单或上传固件。

## 监听与局限

| 来宾绑定 | 进程及依据 |
| --- | --- |
| TCP 80、443，IPv4 和 IPv6 通配 | 主 uhttpd 从 /www 提供界面。 |
| TCP 20001，IPv4 和 IPv6 通配 | dropbear，仅记录来宾监听。 |
| TCP 127.0.0.1:20002、UDP 0.0.0.0:20002 | tmpsvr。 |
| TCP 127.0.0.1:20003 | 第二个 uhttpd。原厂 `/etc/init.d/uhttpd-fw` 创建 /var/firmwares、/var/upgrade，并指定 /var/firmwares 为文档根。来宾中已见目录、进程与监听，未转发或调用。 |
| UDP 1040、5000、5001 | 分别为 tddp、两个 ated_iwpriv 进程。其他 UDP 绑定见各轮 netstat。 |

- 原厂启动脚本尝试访问 `ubi_factory_data`、`ubi_runtime_data`，并报 `partition default-mac is empty`、`partition device-id is empty`、`load user-config error, reset`。包内的三个静态卷无法代替真机工厂数据。固件加载默认配置，来宾存储为内存文件系统，关机不保留配置。不能据此推断分区写入、校验、重启或回滚可用。
- 目标板为 MediaTek MT798x。兼容内核没有提供相同的交换机、无线、校准及专有内核接口，串口可见 `netlink socket create failed`、`awnd init fail` 等。netifd 仅在部分采样出现。conn-indicator 也反复报告 `Connection to ubus failed: /var/run/ubus.sock: No such file or directory`，同时独立的 ubus 查询能返回。无法确认所有子服务可用。没有模拟广域网或云服务。

## 解包与完整性

2026-12-28 在 Tsinghua 服务器的 `~/lab_runs/B16-30/` 执行。主机日志时间为 UTC+8，内核方括号内为来宾启动后的秒数，HTTP 日期为 GMT。样本为 TP-Link Deco X50 3.0，版本 1.3.0 Build 20240227 Rel. 41642。样本 SHA-256 为 `d1d5261fe827d51ed0a6e67f9cbc2c41144bfe330fe286cb0a67f43903461ad8`。

1. `7z` 从 ZIP 提取升级 BIN。BIN 的 `0x1814` 开始是 UBI，PEB 为 131072 字节，数据偏移 4096。保留 209 个完整 PEB，末尾另有 437 字节，以 `SupportList:` 开头。首次未截尾的块对齐警告见 `ubi.txt`。截尾后 `ubi-aligned.txt` 的 5 个 unknown 块是 PEB 204–208，VID 区为全 FF。
2. `ubireader_extract_images` 导出 uboot、kernel、rootfs。工具使用 .ubifs 后缀，实际分别为 uImage、FIT、SquashFS 4.0/XZ。三卷共 202 个数据块，逐块 CRC、顺序及提取结果均通过校验。FIT 与根目录的 `vmlinuz` 一致，见 `ubi-check.txt`。
3. `unsquashfs -s` 报 `xz: error reading stored compressor options from filesystem!`，见 `superblock.txt`。实际解包生成 2410 个文件、242 个目录、450 个符号链接。非特权用户无法在宿主创建 `dev/console`，解包退出码 2，详见 `extract.log`。打包 newc 时加入字符设备 5,1，未在宿主创建设备。完整目录、原镜像目录、file 与 readelf -h 输出见 `layout.txt`。固件 BusyBox、init、procd 和 uhttpd 均为小端 AArch64 ELF64，使用 musl。
4. 先读取 `emu_boot_probe.py`，按要求从 `~/IotAgentQemu` 执行工具。识别出 `aarch64 / musl / uci / /usr/sbin/uhttpd`，退出码 1，结果 `UnsupportedArch`。该分支在写 JSON 之前就返回了，故 `boot.json` 是标准输出 `boot.log` 的逐字节副本。此轮没有 host_port 或 HTTP 响应。后续自建仿真独立记录于 `results.json`。

## QEMU 启动过程

所有 VM 按顺序单独运行，使用 QEMU 10.2.1、virt、Cortex-A53、TCG、2 vCPU、768 MiB RAM、无宿主磁盘或目录共享。网络后端使用 restrict=on 或独立虚拟集线器。只把来宾 Web 端口映射到服务器 127.0.0.1。每次启动均使用干净的内存根文件系统，原厂启动脚本和服务程序未改动。

| 目录 | 试验 | 实测结果 |
| --- | --- | --- |
| `vendor/` | 从 FIT 解出原厂 5.4.124，试跑约 14 秒 | 两路串口均为 0 字节。内核配置启用 MediaTek 和 8250，未启用 PL011、VirtIO PCI 或 MMIO。缺少 virt 的常用串口和网卡驱动，无法定位确切停止点。 |
| `native/` | 换用 6.12.115-0-virt，单网卡运行约 100 秒 | 原厂 init 进入 procd、ubus、rc.d。在 75.37 秒采样时 80/443 已监听，约 79.73 秒出现末尾启动脚本的 drop_caches 日志。缺 eth1–3。 |
| `full/` | 增加三块隔离网卡、桥接和 VLAN 模块，运行约 172 秒 | 约 90.26 秒执行 S99zzzzboot_done，94.69 秒已看到 `/tmp/dut_bootdone` 和 20003 监听。br-lan 获得地址，未接入成员，独立 hub 的网卡有 TX timeout。该轮 BusyBox 不支持 `ps -w`，保留错误原文，末轮改用 `ps`。 |
| `lan/` | 四块网卡均接入独立、受限的 QEMU 用户网络 | eth1–3 被固件分配给 br-wan，br-lan 无成员。eth0 正常，但尝试经 eth1 转发到 LAN 的 HTTP、HTTPS 均超时，curl 返回 28，见 lan/lan-*-root.stderr。 |
| `bridge/` | 增加独立的第五块网卡 eth4 | 使用固件已有的 LAN 桥和地址，启动完成后仅添加桥成员。详见主记录。 |

兼容内核、模块以及仅供挂载、加载模块和观测用的 BusyBox、musl 来自清华镜像的 Alpine 3.21 AArch64 netboot，下载地址和哈希见 `kernel-fetch.log` 与 `netmods.log`。引导脚本和这些工具置于临时 initramfs 的 `/init`、`/lab`，在交给固件前挂载虚拟文件系统、加载驱动，给 eth0 配置 10.0.2.15/24。随后 `exec /sbin/init`，固件自行启动 procd、ubusd、网络脚本和 Web 服务。没有在宿主或来宾另起替代 Web 服务器。首次获得监听及启动完成标记的采样时间是上界。

## 复现和文件索引

在客户端执行以下命令即可按顺序复现五轮。在远端脚本名后加 `--bridge-only` 可只跑末轮 QEMU，仍执行解包和指定的小工具。脚本在服务器上创建新的 `out/replay-时间-PID/`，保留本次记录，并要求 `_work` 未被占用。需能访问镜像源，若滚动更新使下载物哈希发生变化，脚本会停止。端口为动态分配。本次各轮的实际命令与时间以对应目录的 `run.log`、`run.json` 为准。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-30/out/commands.sh'
```

- `console.log` 是末轮 ttyAMA0 原始串口，`observer.log` 是 ttyAMA1 的独立观测输出。各轮目录也保留两路串口及 QEMU 自身的 `qemu.log`。到时由运行脚本发送 SIGTERM 并 wait，退出码 0 不作为固件启动成功的依据。
- `network.txt`、`ps.txt`、`netstat.txt`、`ubus.txt` 截取末轮最后一份完整快照。来宾使用 `netstat -lntup`，部分采样提示只能展示当前用户的进程，快照以实际看到的内容为准。UDP 表示绑定的套接字。
- `http-checks.tsv` 逐条列出来源、URI、响应状态、字节数、正文和原文件哈希、是否相等及在 `probes.txt` 中的起始偏移。后者按表格顺序拼接原始 curl 输出，未添加分隔符。各轮下的 `*-root.txt`、`*-index.txt` 与同名 `.stderr` 分别保存单次原始输出与错误。late 为后期复查，lan 前缀为以 192.168.68.1 为目标的测试。
- `results.json` 汇总工具结果、VM 启停、映射、来宾采样与逐次响应校验。`commands.sh` 为一键复现入口，各辅助脚本位于同目录。`cleanup.txt` 记录最终核查。

在临时子目录中独立复查了解包、模块下载与校验、initramfs 生成和 gzip 完整性，见 `replay-build-check.log`。此次构建复查跳过启动步骤。

本次启动的五个 QEMU 进程均已退出，已执行 `pgrep -a qemu-system` 核对并删除 `_work/`。其他项目的进程未操作。清理前后样本 SHA-256 一致。
