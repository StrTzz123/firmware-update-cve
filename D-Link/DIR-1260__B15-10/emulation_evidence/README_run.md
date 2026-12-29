# B15-10 | D-Link DIR-1260 4.5.2 启动记录

**结果**　QEMU 全系统仿真进入原厂第二阶段，原厂服务管理器自动启动 Web 和 DNS 等服务。经服务器回环端口访问配置向导，HTTP 返回 200，正文逐字节等于样本内文件。可以复现 Web 入口的初始行为。路由器的闪存、交换芯片和无线硬件还不能等效模拟，未验证升级写入、重启或配置持久化。

所有路径均在 Tsinghua 远端。工作目录为 `~/lab_runs/B15-10`，下文相对路径以 `out/` 为准。主证据来自 `lan/`。服务器记录时间为 2026-12-28 20:38:10 到 20:39:18（UTC+8），QEMU 运行 67.97 秒。来宾自行把日期设置到 6 月 19 日，启动顺序以串口、`/proc/uptime` 和宿主时间为准。

## 最终启动和 Web 证据

| 进度 | 依据 |
| --- | --- |
| 原厂预初始化完成 | `console.log` 第 225 行 `Preinit completed`，随后 PID 1 变为 `/sbin/d_init` |
| LAN 接通 | 来宾 `eth2.1` 和 `eth0` 加入 `br0`，后者在内核时间 26.04 秒进入 forwarding。`observer.log` 第 358、588 行均只有一条 192.168.0.0/24 直连路由，经 `br0`，源地址 192.168.0.1 |
| 两阶段完成 | `console.log` 第 347、368 行分别记录 `Boot time (phase 1): 5.20 sec (kernel), 21.57 (user)` 和 `Boot time (phase 2): 5.20 sec (kernel), 37.16 (user)` |
| Web 自启 | `observer.log` 第 222、452 行均为 PID 829 的 `anweb -I 25 -m 80 -i 81`。第 859–861 行是该进程的服务启动日志。最终脚本只配置虚拟网卡、桥接并采集状态，未手动调用 Web 程序 |
| 观测窗口 | 三次采样的来宾 uptime 为 19.47、41.84、61.85 秒。首次 GET 在启动中超时，宿主启动后约 44 秒和 65 秒两次 GET 均收到 303 |

本轮只在宿主 `127.0.0.1` 建立临时转发，使用 QEMU user 网络 `restrict=on`。转发已随虚拟机关停。`host-ss.txt` 只说明宿主监听情况，来宾是否实际监听以 `netstat.txt` 和 `observer.log` 为准。

| 宿主端口 → 来宾 | 操作 | 结果 | 原始文件 |
| --- | --- | --- | --- |
| 45547 → TCP 80 | `GET /` | `HTTP/1.1 303 See other`，`Location: /wizard/index-wizard.html` | `lan/middle-80.raw`、`lan/final-80.raw` |
| 45547 → TCP 80 | `GET /wizard/index-wizard.html` | `HTTP/1.1 200 OK`，含头共 2,256 字节，正文 1,706 字节 | `lan/wizard-80.raw`、`wizard-check.json` |
| 43091 → TCP 81 | `GET /` | 303，跳转到含 `redirect_id` 的向导地址。只记录 Location，未跟随绝对地址 | `lan/final-81.raw` |
| 48215 → TCP 443 | TLS 连接，预期 `GET /` | 原厂启动参数未启用 443，来宾没有该监听。TLS 握手失败，curl 35，未收到 HTTP 响应 | `lan/final-443.stderr` |

向导页与 `/srv/anweb/apps/wizard/index-wizard.html` 的 SHA-256 均为 `b85acbd86c22a563da830e2ca42615b91b5f2192f22afaeecce75f929a06a471`。仅访问了根路径和根路径返回的相对向导链接，未提交表单、登录、上传镜像或运行升级程序。未验证浏览器脚本或整个管理界面。

### 来宾最后一次采样

| 进程 | 端口 | 验证范围 |
| --- | --- | --- |
| `anweb` PID 829 | TCP 80、81、5353、5454 | 80 与 81 有 HTTP 应答。服务自身把后两项标为 SafeDNS 拦截服务，未向它们发请求 |
| `dnsmasq` PID 806 | TCP/UDP 53、UDP 67、UDP6 547 | 观察到绑定。日志提示尚无上游 DNS |
| `Deuteron` PID 103 | TCP 4443 | 仅确认进程与监听的对应关系，未推断上层协议 |
| `locdns` PID 816 | UDP 137、5355 | 仅确认绑定 |
| `tinysvcmdns` PID 820 | UDP 5353 | 与 anweb 的 TCP 5353 分属不同协议 |

`services.tsv` 将最后一轮 `/proc/net/tcp{,6}`、`udp{,6}` 的 socket inode 和 `/proc/PID/fd` 对照。`netstat.txt` 是来宾 `netstat -lntue` 的原始串口片段。`:::80` 和 `:::81` 也实际接受了本次 IPv4 转发。

## 样本和启动方法

- `sample.fw` 为 15,054,697 字节。SHA-256 为 `a7455b914543860feb722b982a7afc510d3857575acace4774b7801cd037e3a3`。`input.txt`、`versions.txt` 和 `cleanup.txt` 可核对前后哈希、大小、修改时间。
- uImage 名 `DIR_1260_MT7621D`，原始内核为 LZMA。SquashFS 4.0/xz 起点 `0x340000`（3,407,872），长 11,646,778 字节。`VERSION` 标明 `DIR_1260_MT7621D_NON4RU`、4.5.2、数据模型 2.189.3。主要 ELF 为 MIPS32r2、小端、o32，动态加载器为 `/lib/ld-uClibc.so.0`。`fw_upgrade` 是静态 ELF。
- `layout.txt` 含 `file`、`readelf -h`、解释器、依赖和 2,885 条原始目录项。普通用户 `unsquashfs` 返回 2，`unpack.log` 记录了 137 个设备节点的权限错误。已解出 1,917 个文件、544 个目录和 287 个符号链接。`pack.py` 从原始清单把节点的类型、权限和主次设备号直接写入 cpio，无需宿主创建设备节点。
- 采用 `qemu-system-mipsel` 10.2.1、Malta、24Kf、256 MiB、TCG 和服务器已有的 Debian `vmlinux-4.19.0-21-4kc-malta`。使用固件用户空间和内存根文件系统，未引导原机 U-Boot 和 MT7621 内核。`/lab/init` 加载 PCnet、802.1Q、网桥、连接跟踪等模块，将 dummy 接口命名为 `eth2`，再以 PID 1 执行原厂 `/sbin/init`。原厂创建 VLAN 和网桥后，`/lab/observe.sh` 将无地址的 PCnet `eth0` 接入 `br0`。
- 服务器已有 `mii.ko` 与 `pcnet32.ko`。另从 Debian 下载可匹配的 [Malta 模块包](https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mipsel.deb) 及 [静态 BusyBox](https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_mipsel.deb)，只在 `_work/` 解开。按 Debian Packages 索引校验 SHA-256，并以 `cmp` 确认包内核与本地内核完全相同。索引条目见 `kernel-package.txt` 与 `busybox-package.txt`。来宾 `/lab/busybox` 提供观测工具和接口改名功能，固件二进制未改动。

## 逐轮记录及限制

| 目录或文件 | 运行情况 |
| --- | --- |
| `boot.log`、`boot.json`、`boot.status` | 按要求先从 `~/IotAgentQemu` 运行 `emu_boot_probe.py`，`mipsel/uClibc`、`bus_mode=none`、`web_daemon=""`、`NoWebDaemon`，退出 1。没有 host_port 或 HTTP 结果。脚本在写 JSON 前提前返回，故将标准输出中的合法 JSON 按字节复制为 `boot.json` |
| `native/` | 原厂 init 首次运行，记录至 phase 1，HTTP 未就绪。固件 BusyBox 无 netstat，尝试用本地演示目录的辅助 BusyBox，单独调用其加载器返回 `Standalone execution is not enabled` |
| `extended/` | 运行约 74 秒，已过 phase 2。只见 TCP 4443，未见 Web 服务。演示工具副本改为使用其私有加载器，netstat 仍报 `bogus data on line 2`，保留原始 proc 记录 |
| `assisted/` | 在原厂初始化后手动运行 `/usr/sbin/anweb -D`。默认参数启用 80、443、81、4445、5353、5454，80/443/81 的 GET 均返回 303。其中 443 使用 curl -k，仅验证 TLS 下的 HTTP 应答。静态 BusyBox 不支持 netstat 的 -p，后面改用 -lntue 并比对 inode |
| `network/` | 补齐网桥、VLAN 和虚拟 eth2 后，原厂自动拉起 anweb、dnsmasq。观察脚本发现已有 anweb，未手动启动。eth0 与 br0 同为 192.168.0.1，出现两条同网段路由，转发访问超时。辅助 brctl 的 show 参数不受支持，后续改用 sysfs |
| `lan/` | 消除重复地址并桥接 eth0，固件自行配置 LAN 和服务，HTTP 及正文校验成功。本轮没有备用的手动 Web 启动逻辑 |

**仍然存在的硬件差异**　`console.log` 第 215–223 行记录 `update_boot_worker: reading boot MTD failed, abort`、`UPDATE BOOT FAILED!` 和后续恢复提示。第 296 行有 `d_mtd_write(config, 4096, tlv_buf, 885) error: 2`。设备节点无法替代真实 MTD 分区，恢复提示不能证明闪存写入成功。另见 `Can't get mac`、`d_arch_mtk_mii_mgr_low` 的 `ioctl error`、`Unable to load WiFi kernel module mt7603_wifi` 和 `d_arch_wifi_up error`。原机模块目录为 `3.10.108+`，与 Malta 内核不同。网络替代方案仅使 LAN 和部分服务可用。另有 `fill_cert_info[105]: Invalid private key`，无法单凭此条判定其与 HTTPS 启动参数的关系。

## 复现与文件

从客户端执行下列命令。脚本默认重做初始探测和最终 LAN 方案，结果另存 `out/replay-*/`。附加 `--all` 将串行运行表中全部五轮方案。需要同一远端环境及 Debian 包下载条件。`_work/` 已存在时脚本会退出，以免覆盖其他任务。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-10/out/commands.sh'
```

- 每轮 `qemu.cmd` 和 `*.cmd` 保留实际命令及当次端口。`run.json` 记录进程、时间、端口映射及各次 curl 返回码。`qemu.log` 记录退出原因，最后的 signal 15 为采样后由运行脚本主动结束。
- `console.log` 是 ttyS0 内核与原厂串口，`observer.log` 是 ttyS1 的进程、网卡、套接字、模块与日志采样。顶层文件对应 `lan/`。`probes.txt` 分段收录 curl 命令、标准错误及含响应头的原始输出。每轮 `*.raw` 和 `*.stderr` 为未拼接的原件，0 字节表示没有 HTTP 响应。
- `pack.py`、`init`、`observe.sh`、`run.py` 在各轮目录中保留对应版本。`summary.py` 生成端口对应表、探测汇总及页面校验。运行时启用项目锁，脚本在 finally 中仅终止并等待自身的 QEMU 子进程。`cleanup.txt` 只展示其他任务的 PID 与进程名。

## 干净目录复跑及终检

删除首轮 `_work/` 后执行 `bash out/commands.sh`，返回码 0。结果见 `replay-20261228-204034-bJeDUD/` 与 `replay.log`。复跑的 QEMU 时间为 20:42:02 至 20:43:11，端口按运行时动态选择。`127.0.0.1:46479` 转发至 80，再次观察到原厂 `anweb` 自启、根路径 303、向导 200，正文与原文件一致。81 返回 303，443 仍未监听。

`checks.txt` 为从项目根目录执行 `python out/verify.py` 的结果，涵盖原始探测输出、文件数、逐轮时间和 PID、原始响应长度、两个最终方案的自启与页面校验。所有本项目 VM 依次运行并已退出。复跑目录的 `cleanup.txt` 记录了最后的进程检查、临时目录删除及样本哈希校验。未操作其他项目的进程。
