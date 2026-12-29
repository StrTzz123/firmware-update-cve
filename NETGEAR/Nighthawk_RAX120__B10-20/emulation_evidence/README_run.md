# NETGEAR RAX120 V1.0.0.84 固件启动记录

**结论**　使用通用 ARM64 内核后，原固件用户空间已进入多服务运行状态，串口第 571 行出现 `DUT_boot_up_done`。主记录的 HTTP 和 HTTPS 首页在启动标记出现前后均返回 500，管理页面与升级流程尚未验证通过。原厂内核启动状态不明。全程仅在远端操作。

可先看 [结果汇总](summary.json)、[串口](console.log)、[来宾监听](netstat.txt)、[HTTP 记录](probes.txt) 和 [复现脚本](commands.sh)。

## 环境与输入

- 在 Tsinghua 远程 Linux x86_64 主机执行。SSH 使用 `ssh -o BatchMode=yes Tsinghua`。工作目录为 `~/lab_runs/B10-20`，所有实验产生的文件都放在这个目录内。本文时间采用远端 UTC，方括号中的内核时间为启动后秒数。
- `sample.fw` 是 39,968,908 字节的 ZIP。SHA-256 为 `e14b2097433ebe1e879ec27722c04f4b9e3379d43b668bf8dac16e6ed248160f`。内含 `RAX120-V1.0.0.84.img` 和发布说明。镜像起始为 RAX120 头，0x80 是 ARM64 OpenWrt FIT，0x168 是 gzip 内核，0x580080 是小端 XZ SquashFS 4.0。
- `layout.txt` 收录目录、链接、原始权限、架构和 ELF 头。镜像有 3,789 条记录，包括 3,142 个普通文件、483 个符号链接、163 个目录和一个字符设备。普通用户解包时只缺 `/dev/console`，`unsquashfs` 返回 2，原始报错在 `unsquashfs.log`。打包时按原始清单重建权限和设备号 5,1，没有在服务器上创建设备节点。
- `/init` 是 shell 脚本。BusyBox、`/sbin/init`、procd、lighttpd 和 net-cgi 均为 ELF64 小端 AArch64，解释器为 `/lib/ld-musl-aarch64.so.1`。工具报告的 libc 候选列表另见 `boot.json`。

## 各轮记录

| 轮次 | 实际执行与观测 | 证据 |
| --- | --- | --- |
| 指定脚本 | 在 `~/IotAgentQemu` 中按要求运行，识别 `/usr/sbin/lighttpd`，返回 `UnsupportedArch`，退出 1。未创建 VM、host_port 或响应。早退分支不写 JSON，故验证 stdout 后逐字复制为 `boot.json`。 | `usage.txt`、`boot.log`、`boot.exit` |
| 固件内核 | 从 FIT 提取 Linux 4.4.60，使用由样本根文件系统生成的 initramfs和 `rdinit=/init`。16 秒后 timeout 退出 124，串口为 0 字节。内核启用 MSM 串口，未启用 PL011、VIRTIO_MMIO、VIRTIO_NET。无法从静默串口推断准确停机位置。 | `config.fw`、`kernel.fw.txt`、`qemu.fw.log`、`console.fw.log` |
| native | 改用 Debian ARM64 内核。BusyBox insmod 报 `can't change directory to 'lib/modules/6.1.0-50-arm64'`。能看到 procd、启动完成标记及 lighttpd 监听，但缺网卡，两次 HTTP 和 HTTPS 均超时。 | `native/` |
| virt | 为匹配的模块建立内核版本目录，加载 virtio、网桥，配置 br0。lighttpd 可访问，HTTP、HTTPS 两次均为 500。日志记录 `mtd_get_dev_info failed`。 | `virt/` |
| defaults | 在内存副本的 S10boot 调用 datalib 后执行检查，尝试固件自带的 `config default`，同时补入镜像自带的版本与区域文件。命令返回 0，但日志打印 `Fail!`，LAN 地址仍为空，两轮均为 500。 | `defaults/`、`defaults.sh` |
| ramcfg | 为来宾加入空白的 2 MiB 配置 MTD。datalib 自动恢复默认值并成功保存。固件将唯一网卡改名为 eth4，接入 brwan。br0 下没有网卡，转发请求超时。约 90 秒触发末次探测，回收进程。 | `ramcfg/`、`ramcfg.sh` |
| lan（主记录） | 保留内存配置分区，添加 eth1 至 eth5 五个 dummy 口。由原固件创建网桥和配置地址，不改原启动脚本、Web 程序及 Web 配置。到达 S95done 的 `DUT_boot_up_done!!!!!!!!!!`。HTTP 与 HTTPS 均能收到服务器响应。 | `lan/`、`lan.sh` |
| diagnostics | 单独再启动一次，只在来宾内存中的 lighttpd 配置里加请求处理、文件缺失和子进程 stderr 日志。 | `diagnostics/`、`diagnostics.sh` |

## 主记录的运行条件

- QEMU 10.2.1，`qemu-system-aarch64`，virt/GICv2，cortex-a57，TCG、单核、768 MiB。使用 Debian Bookworm 的 Linux 6.1.0-50-arm64 及匹配的设备模块。Debian 安装程序的 initrd 仅用于取模块，实际用户空间来自样本。固件归档与补充归档串接，`/lab/start` 加载设备、启动只读观测任务后 `exec /init`，固件随后执行 `/sbin/init`，PID 1 最终为 `/sbin/procd`。
- 虚拟 NAND 配置分区只在来宾 RAM 中存在，首次内容为 0xff，几何参数采用实验值 2 MiB、128 KiB 擦除块和 2 KiB 页。仅模拟读写擦除，不模拟 ECC、坏块、OOB 或掉电持久化。Debian 该版内核未提供 mtdram 和 block2mtd，故交叉编译了来宾专用的 `lab_config.c`。仅在 QEMU 内加载。内核记录模块未签名和 taint，见 `console.log`。没有挂载宿主机磁盘或传入物理闪存。
- 时间线可在 `console.log` 核对。约 3.51 秒配置分区就绪，4.96 秒固件控制台就绪，5.97 秒进入 preinit，10.34 秒进入 procd init。首次读空白配置输出 `Fail!`，随后出现 `Resetting to default values ...`、`The data center is Running ...` 和 `Saving Data... Done!`。在 `observer.log` 中可核实 `lan_ipaddr=192.168.1.1` 及 datalib 进程。

## 主记录的网络和 HTTP 结果

来宾 LAN 网桥 `br0` 的地址为 `192.168.1.1/24`，成员为 eth0、eth1、eth2、eth3 和 eth5。WAN 网桥 `brwan` 只有 eth4。仅 eth0 使用带 `restrict=on` 的 QEMU 用户态网络，其他五口无外部后端。宿主机只在回环地址转发两个 Web 端口，监听记录见 `ss.txt`。这些端口在本次 VM 结束后已释放。

| 宿主机本次端口 | 来宾端口 | 首轮 | 启动标记后的复测 |
| --- | --- | --- | --- |
| 127.0.0.1:50601 | 192.168.1.1:80 | 21:04:00 UTC，HTTP 500 | 21:05:53 UTC，HTTP 500 |
| 127.0.0.1:52421 | 192.168.1.1:443 | 21:04:01 UTC，HTTP 500 | 21:05:53 UTC，HTTP 500 |

在服务器上运行 curl，发送 `GET / HTTP/1.1`，Host 为 `192.168.1.1`。HTTPS 使用 `-k`，握手协商 TLS 1.2，未校验证书。四次 curl 均以 0 退出，每次收到 534 字节，状态行均为 `HTTP/1.1 500 Internal Server Error`，服务器标识为 `lighttpd/1.4.45`。21:04:39 UTC 额外使用浏览器常见 Accept、语言和 User-Agent 请求头，结果相同。没有跟随跳转、登录、提交表单或执行升级。

`netstat.txt` 是最后一次完整的来宾 `netstat -lntup` 原始输出。下列为稳定或有明确程序归属的服务，除两项 Web 转发外均只在来宾中观察，未逐个发起连接。

| 程序 | 监听 |
| --- | --- |
| lighttpd | TCP 80、443，IPv4 和 IPv6 |
| dnsmasq | TCP 和 UDP 53 |
| udhcpd | UDP 67 |
| miniupnpd | TCP 5555、UDP 1900 |
| potval、afpd | 分别为 TCP 3333、548 |
| nmbd、avahi-daemon | 分别为 UDP 137/138、5353 |
| datalib | 来宾 127.0.0.1 上的 UDP 2313 |
| telnetenable | 来宾 192.168.1.1 上的 UDP 23，未见 TCP 23 监听 |

## 未完成的功能与证据

- `/etc/lighttpd/lighttpd.conf` 指向 `/www`，`30-cgi.conf` 把请求交给 `/usr/sbin/net-cgi`。服务器返回错误页，Web 管理首页不可用。恢复配置和网桥后这个状态仍然存在，不能单凭状态码归因于缺失的闪存分区。
- QEMU virt 没有提供 Qualcomm 交换芯片、板级区域数据和完整 NAND 布局。主串口出现 `SSDK Init Fail! RV[-26]`、`The firmware can not recognize the Region in flash!`、`Disable wireless function!` 及 `lang_flash or pot flash partition is missing ...`。jnl 和 ufsd 报 `module PLT section(s) missing`。OpenVPN 的证书提取和部分防火墙初始化也失败。此环境不能验证无线、物理端口、真实刷写或掉电后的升级行为。

### 500 的定位范围

诊断轮的 `GET /` 进入 `mod_indexfile`。随后一次单独的 `GET /index.htm` 也收到 500，响应在 `diagnostics/index.http`，请求过程在 `diagnostics/index.trace`。对应的 `diagnostics/observer.log` 在 21:07:48 记录了以下原文。

```text
(response.c.591) -- file found
(response.c.592) Path         : /www/index.htm
(response.c.753) -- handling subrequest
(response.c.754) Path         : /www/index.htm
```

文件为 8,168 字节。直接请求页面仍失败，说明问题已越过网络转发和查找页面文件的步骤。日志没有给出具体的 CGI 退出原因。该轮还观察到 `/tmp/firmware_region`、`/tmp/lang_file`、`/tmp/mnt` 缺失，两个临时板卡标识文件长度为 0。这些是运行环境的已知差异，未证明与 500 存在因果关系。`=== STDERR ===` 后的 `ls:` 行来自观测脚本的路径检查。相关固件配置摘录保存在 `web-config.txt` 和 `boot-context.txt`。

## 复现和证据索引

在远程服务器上执行 `bash ~/lab_runs/B10-20/out/commands.sh` 可重建主记录。需要同时复现早期尝试和扩展日志时执行以下命令。

```sh
ssh -o BatchMode=yes Tsinghua 'WITH_BASELINES=1 WITH_DIAGNOSTICS=1 bash ~/lab_runs/B10-20/out/commands.sh'
```

- 所有 VM 串行运行。脚本会检查样本摘要、拒绝覆盖已有的 `_work`，将新结果写入 `out/replay-时间戳-PID/`，退出时清理自己创建的临时目录。端口由运行时动态分配，以每次的 `ports.json` 为准。
- 依赖远端已有工具和 Debian Bookworm 下载源。使用 Debian 官方 SHA256SUMS、Packages 索引提供的摘要，并从清华镜像下载。首轮确认摘要后固定在 `debian.sha256`、`kernel-package.txt`、`build.sha256`。若镜像的 current 目录滚动更新，校验将失败，需要对应版本的原文件。所有 deb 只解包到实验目录，没有安装到服务器。前期工具链选择与缺少 libsframe 的错误保留在 `build-first.log` 和 `build-missing-libsframe.log`，补齐依赖后的记录见 `build-packages.log` 和 `build.log`。
- `mkinitrd.py` 生成固件归档，`lan.sh` 是来宾启动前的设备准备和观测脚本，`runvm.py` 保存每轮 QEMU 实参、PID、探测和退出状态。各轮的 `run.log` 记录 UTC 时间。顶层 `console.log`、`observer.log`、`netstat.txt`、`ss.txt`、`ports.json`、`run.log`、`probes.txt` 与 `lan/` 下对应文件逐字一致。
- `probes.txt` 包含命令、响应和退出码。`lan/http-*.raw`、`lan/https-*.raw` 是 curl 保留的响应头和正文，`*.trace` 为 curl stderr，`lan/browser.http` 为额外请求的响应。HTTPS 文件保存解密后的 HTTP 内容。`summary.json` 由 `summarize.py` 汇总，原始输出优先。其他轮次也各自保留原始记录。早期观测通道未分离时，快照与内核输出均在该轮的 `console.log` 内。
- 使用 `pgrep -a qemu-system` 检查运行前后状态。`qemu.before` 和 `qemu.after` 仅记录 PID 与程序名，避免收录其他任务的完整命令行。清理结果和样本校验见 `integrity.txt`。独立运行脚本已逐步执行，整合后的复现入口另做了语法检查。
