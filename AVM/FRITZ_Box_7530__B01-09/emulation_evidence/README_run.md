# B01-09 · FRITZ!Box 7530 全系统仿真记录

2026-12-28，清华服务器 Tsinghua，目录 `~/lab_runs/B01-09/`。时间以宿主机 `run.log` 的 UTC+08 为准。客机先用 UTC，随后按固件配置切换时区，串口中还混有内核的相对秒数。

## 结论

**原厂登录页可访问，硬件相关功能未完整启动。** 使用 QEMU ARM 全系统、通用 Linux 内核和完整的原厂根文件系统。PID 1 为原厂 BusyBox init，原厂 supervisor 启动了 ctlmgr。没有修改固件二进制，也没有用独立 HTTP 服务器代替。最终一轮中，`/var/html` 指向 `/usr/www/avm`，响应正文包含 FRITZ!Box 7530 和登录脚本。只请求了根路径，未登录、上传、执行升级或验证刷写流程。

## 样本和环境

- `sample.fw` 为 GNU tar，41,881,600 字节。包内 `var/content` 标识 Fritz_Box_HW236，版本 08.26，Build 138690，`var/version` 为 164.08.26。
- `var/tmp/filesystem.image` 为 SquashFS 4.0、小端、XZ。解包得到 13,369 个普通文件、927 个目录和 856 个符号链接。完整文件表及主程序 `file`、`readelf -h/-A/-d` 输出见 `layout.txt`，解包统计见 `extract.log`。
- 用户态为 ELF32、ARMv7、小端、EABI5 soft-float、uClibc。原厂模块目录为 `/lib/modules/4.4.271`。本次未使用包内的板级 `kernel.image`，采用服务器现有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和同目录配套模块。内核与模块散列在 `layout.txt` 末尾。
- QEMU 10.2.1，`virt,highmem=off`、Cortex-A15、单核 TCG、512 MiB、串口 ttyAMA0。完整 rootfs 按原权限打包为 newc，并追加设备节点、观察脚本、virtio 网卡与随机数模块。无持久磁盘。仅启用受限用户网络 `restrict=on`，仅在宿主 127.0.0.1 转发两端口。

## 启动过程

1. 在 `~/IotAgentQemu` 调用指定的 `emu_boot_probe.py --probe "GET /"`，返回码 1，`arch=armel`、`web_daemon=""`、`outcome=NoWebDaemon`。工具提前返回，没有创建 VM、host_port 或 HTTP 响应。此分支只向标准输出打印 JSON，故 `boot.json` 从 `boot.log` 原样复制。固件的 Web 服务由链接 `libwebsrv.so.2` 的 `/usr/bin/ctlmgr` 提供。
2. `stock/` 中，观察脚本只准备网卡并采集状态，执行原厂 `/sbin/init → /etc/inittab → /etc/boot.d/1`。反复出现 `Waiting for Urlader-Env '/proc/sys/urlader/environment'`，未发现 TCP/UDP 监听。HTTP 连接被重置，HTTPS 握手失败。
3. `board/` 在客机内用 tmpfs 模拟 URLADER，保留原有 sysctl 子目录，并从原厂 TFFS 节点表建立 56 个临时文件。supervisor 和 svlogd 启动，但只读模拟文件导致 `can't create /proc/sys/urlader/environment: Read-only file system`。缺少出厂字段时，untrustedd 报 `keyinput too short: 53` 后中止，未进入网络服务阶段。
4. `factory/` 改成可写临时环境，模拟版本号写回。测试序列号及出厂参数在客机中随机生成，选择 avm、049、de，并将 ttyMSM0 映射到 ttyAMA0。tffs、untrustedd 和 environment 阶段继续执行，ctlmgr 报就绪，出现 80/443 监听。但 `multid` 报 `DHCPD: lan doesn't exist`，后续快照中 eth0 丢失 IPv4。两次转发请求均超时，curl 返回 28。
5. `lan/` 将唯一的 virtio 网卡从 eth0 改名为 lan，配置出厂网段 192.168.178.1/24。脚本会在地址丢失时补回。此配置模拟 LAN 接口，未构造实体交换机或多口桥。客机同时出现 lan:0 的 169.254.1.1 和 lo 的 127.0.0.1。

## 最后一轮的 HTTP 实测

宿主机转发由 QEMU PID 1559416 持有，已在 22:22:06 退出。下列端口只在该轮运行期间有效。客户端均为宿主机 curl，连接 127.0.0.1，禁用了代理，没有跟随跳转。

| 请求 | Host 头 | 宿主端口 → 客机端口 | HTTP 状态 | curl 返回码 | 原始响应 |
|---|---|---|---|---|---|
| HTTP GET / | 192.168.178.1 | 56675 → 80 | 200 OK | 0 | `ip-host.raw` |
| HTTP GET / | fritz.box | 56675 → 80 | 200 OK | 0 | `http.raw` |
| HTTPS GET / | fritz.box | 34595 → 443 | 200 OK | 56 | `https.raw` |

三个响应各 9,037 字节，含头部和 8,197 字节的 HTML 正文，均包含机型、`/js/login.js` 和闭合的 `</html>`。HTTPS 探测用 `-k`，未验证证书信任链。TLS 1.3 握手成功，收到了 200 和页面，但读取结束时报 `curl: (56) OpenSSL SSL_read: OpenSSL/3.5.5: error:0A000126:SSL routines::unexpected eof while reading, errno 0`。不能把该次 HTTPS 传输判作无错误完成。

## 客机监听与启动边界

| 客机程序 | 实测 TCP | 实测 UDP 主要端口 |
|---|---|---|
| ctlmgr | 80、443、8182–8186 | 另有动态端口 |
| scgi_server、avmcounterd | 分别为 127.0.0.1 上的 8187、8188 | — |
| multid | 53 | 53、67、5353、5355 |
| upnpd | 49000、49200、49443 | 1900 |
| pcpd | — | 5351 |
| luacgi | 11254，仅最后一次采样观察到 | — |

只对 80 和 443 做了 HTTP 请求。其他端口来自客机 `netstat -lntup`，不代表协议功能已通过测试。宿主机 `ss-host.txt` 只反映 QEMU 转发。最终一轮共 14 次完整快照，未触发补回 LAN 地址的分支。

原厂 supervisor 已报告 `sysinit.target`、`network-pre.target`、`broadband.target` 和 `ctlmgr.service notified: ready`。观察期内未见 `network.target` 或 `multi-user.target` 到达记录。日志中多项板级服务失败。普通文件只能模拟一部分 TFFS 行为，无法据此判断持久化、重启和升级是否正常。

| `console.log` 行号 | 证据 |
|---|---|
| 200、219 | virtio 网卡改名，随后 TFFS 报 `can't get TFFS Major-ID` |
| 374、688 | 通用内核缺少 `kdsldmod` 和 `vrx518_tc` |
| 446、450、691 | 到达 sysinit、network-pre 和 broadband 阶段 |
| 934、949 | `Initialisation of wandmod [FAIL]` 和 `WLANLIB: wlan_plugin_init:1320: failed!` |
| 1176 | ctlmgr 通知就绪 |

## 文件与复现

- 顶层的 `console.log`、`netstat.txt`、`ss-host.txt`、`probes.txt`、`run.log`、`qemu.cmd` 与各 curl 输出来自 `lan/`。四个轮次子目录各自保留原始记录。`console.log` 合并串口和 QEMU 标准错误，包含内核启动、进程、地址、监听表和 `/proc/net` 记录。串口有异步日志穿插，`netstat.txt` 按标记原样摘录。
- `*.raw` 保存 curl 的响应头和正文，`*.stderr` 保存详细交互与错误。`probes.txt` 用文件名分隔各段。`summary.json` 索引每轮 PID、目标、服务、监听和探测结果。`boot.json` 仅描述最初的工具调用。
- 在客户端运行 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B01-09/out/commands.sh'` 可顺序复现。脚本使用 `run_vm.py`、`guest-init.sh`、各轮环境脚本、`probe-ip.sh` 和 `summarize.py`，重跑输出放入新的 `out/replay-*`，已有 `_work` 时停止以免覆盖。各轮等待时间从 QEMU 启动计起，实际服务就绪时间受负载影响。宿主端口、PID 和临时出厂参数随运行变化。
- 每轮均在下一轮前终止并等待本轮 QEMU 退出。日志末尾的 signal 15 来自测试脚本主动结束采集。四个 PID 均已退出。`cleanup.txt` 记录 `pgrep -a qemu-system` 的筛选结果、临时目录删除及样本复核。共享服务器上其他任务的 VM 保持运行。`sample.sha256` 保存解包前的散列。

