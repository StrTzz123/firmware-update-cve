# B16-12 固件全系统仿真记录

2026-12-28 在清华服务器 `manakaao` 运行。工作目录为 `~/lab_runs/B16-12/`，下文文件名均相对于 `out/`。宿主机日志使用 UTC+8，来宾 `logread` 使用 UTC+3。启动耗时以串口内核时间和宿主机 `run.log` 为准。

## 结论

**用通用 ARM64 内核和样本自己的根文件系统，QEMU 能走完原厂用户空间的启动流程，并显示 LuCI 登录页。** 两组串口中都可以看到 `procd: - init complete -`。原厂内核未取得可确认启动的串口输出。无线、闪存和控制器连接仍有硬件或环境依赖。

| 实测项 | 基线，未模拟 factory | 模拟 factory 的对照组 |
| --- | --- | --- |
| 本机转发到来宾 TCP 80 / 443 | 39555 / 47735 | 36173 / 34131 |
| HTTP 与 HTTPS 的 `GET /` | 均为 200，正文与固件首页一致 | 均为 200，正文与固件首页一致 |
| HTTP `GET /cgi-bin/luci/` | 403，Qtech 登录表单 | 403，Qtech-1201 登录表单 |
| 启动完成信号 | 已看到 procd 的 init complete | 已看到 procd 的 init complete |
| 升级服务 | 旧版 selfupgrade 存活，selfupgrade2 读取 factory 时退出 | 两代服务均存活，firmware2 状态为 IDLE |

以上均为这次运行时的映射，仅绑定服务器的 `127.0.0.1`，随 QEMU 退出失效。未登录、未提交表单、未上传或执行升级，未连接真实设备。

## 样本和解包

- `sample.fw` 为 15,309,632 字节 GNU tar，SHA-256 为 `d5f85f27605ee7a8ae0ba14286ffd71be576ce7343977bc30f1c575c1fb6fe19`。包中目录是 `sysupgrade-qtech_qwp-86/`，含 CONTROL、kernel 和 root 三个文件。
- CONTROL 标明 `qtech_qwp-86`。FIT 中的 LZMA 内核为 Linux 5.15.155，另有 QTech 的设备树。root 为小端 SquashFS 4.0、XZ 压缩，共 3,310 个 inode。系统是 Wimark Firmware v1.14.0-e，修订号 r0-febbf24，目标为 mediatek/filogic，用户空间为 AArch64、musl、UCI。
- 用 tar 和 unsquashfs 解到 `_work/rootfs`。普通账户运行 unsquashfs 返回 2，原因是没有创建字符设备 `dev/console` 的权限。第一次解包采用较严格的 umask，随后以 022 在私有临时目录重解以保留文件读执行权限。两份原始输出见 `extract-first.log` 和 `extract.log`。归档生成时直接写入 newc 设备项 5:1，无须在宿主机创建设备或使用 sudo。加上根目录和控制台后 inode 数与镜像相符。
- `layout.txt` 包含 tar 目录、SquashFS 原始文件清单、符号链接及权限，另有 BusyBox、init、procd、netifd、uhttpd、rpcd 等 10 个 ELF 的 file 和 readelf -h 输出。`fit.txt` 记录 FIT 属性、偏移及哈希。`boot-inputs.txt` 记录关键启动文件摘要与相关脚本行。

## 启动尝试和失败原文

1. 先在 `~/IotAgentQemu` 下以指定 Python 运行 `emu_boot_probe.py`，仅传 `--probe "GET /"`。识别到 `/usr/sbin/uhttpd`，但 `supported_by_substrate=false`，返回 `UnsupportedArch` 和退出码 1。此分支尚未创建 VM，无 host_port 或响应。脚本在写入 --json 前返回，故将通过 JSON 解析的 stdout 原样复制到 `boot.json`，与 `boot.log` 完全相同。
2. 提取 FIT 中的 5.15.155 Image，在 virt 上试原始用户空间，不加网卡。gzip 版的 QEMU 退出码为 0，`vendor.console.log` 为空。基线完成后又用未压缩 CPIO 重试，32 秒观察期内仍无串口输出，由 timeout 停止，退出码 124。详情见 `vendor*.stderr.log`、`vendor*.exit` 与 `vendor-raw.time`。原厂 Image 中查到 ttyS、ns8250，未检出通用内核中可见的 arm,pl011、ttyAMA、virtio_net，详见 `kernel-drivers.txt`。串口或板级设备不匹配是合理推测，无法从空日志断定内核停在何处。
3. 从 [OpenWrt 23.05.5 armsr/armv8](https://downloads.openwrt.org/releases/23.05.5/targets/armsr/armv8/) 只下载 generic-kernel.bin 和校验清单。将下载内容与清单及固定 SHA-256 比对，详见 `kernel.txt`。通用内核为 5.15.167。首次使用 gzip CPIO，串口报 `Initramfs unpacking failed: compression method gzip not configured`，随后出现 `Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)`，见 `attempt-gzip/console.log`。因此改用未压缩 newc。
4. 首个未压缩试验在约 40 秒探测，报 `curl: (28) Operation timed out after 14002 milliseconds with 0 bytes received`。约 57 秒的进程快照还在 S35，尚未到 S50uhttpd。最初的等待逻辑过早结束，见 `attempt-early/`。之后改为约 90 秒首测，并在 rc 脚本运行完后复测。
5. 基线使用 virt、Cortex-A53 两核、768 MiB、TCG、virtio-net、QEMU 用户态网络，设置 `restrict=on`。无宿主机文件共享，无可写物理磁盘。使用 QEMU 自带的 virt 设备树。仅在生成的来宾 CPIO 加入板名和日志脚本，保留原有 `/init`、`/sbin/init`、procd、启动脚本和 Web 文件。板名钩子设置 `qtech,qwp-86`，让原厂网络脚本选用 eth0。板名和型号字符串为来宾适配值，底层硬件仍是 virt。网络地址由来宾 netifd 和 DHCP 配置，uhttpd 经原厂 S50 脚本启动。
`initramfs-check.txt` 逐项核对了实际启动归档。相对原厂 CPIO，两套通用内核归档都保留了 3,309 个非根条目的内容、权限、属主及设备号。该文件还列出了新增的 3 个基线条目、6 个对照组条目和各归档的 SHA-256。

## 基线证据

| 时点 | 观察 | 位置 |
| --- | --- | --- |
| 内核 2.30 秒 | `Run /init as init process`，随后按原脚本切换到 tmpfs | console.log 第 151 行 |
| 15.17 秒 | `procd: - init -`，ubusd 已启动 | console.log 第 160 行 |
| 约 56 秒 | 快照中出现 S50uhttpd，随后生成自签名证书 | console.log 第 372 行起 |
| 宿主机约 90 秒 | HTTP 与 HTTPS 首页均可读，LuCI 要求登录 | run.log 和 early-*.http |
| 105.30 秒 | eth0 接入 br-lan，后者获得 10.0.2.15/24，uhttpd 已在 80、443 监听 | console.log 第 943 行起 |
| 105 至 184 秒的两次快照 | S95done 等待原有 `/etc/rc.local` 的 `sleep 120`，此时 uhttpd 已监听 | console.log 和 boot-inputs.txt |
| 约 232 秒 | procd 输出 `- init complete -`，完成尾部 S99 脚本 | console.log 第 1696、2275 行，后者来自 logread |
| 236.13 秒起 | 取得最后一轮来宾日志和监听快照，复测三个请求，约 242 秒后停止基线 VM | console.log 第 1697 行起，run.log |

### 网络与 HTTP

- 来宾 `netstat -lntup` 记录了 uhttpd 的 TCP 80、443，Dropbear 的 TCP 51954，dnsmasq 的 TCP/UDP 53，odhcpd 的 UDP 547，umdns 的 UDP 5353。另有动态 UDP 端口，详见 `netstat.txt`。只为两个 Web 端口设置了回环转发，`host-ss.txt` 是宿主机的监听记录。其余服务只观察来宾状态，未向其发送请求。
- HTTP 与 HTTPS 首页响应各 1,031 字节，含 838 字节正文。两轮正文的 SHA-256 均与样本首页相同，见 `index.sha256`、`verification.json`。页面使用 HTML meta refresh 指向 `cgi-bin/luci/`。HTTPS 测试使用 curl -k 以接受来宾自签名证书，未检验证书信任链。
- HTTP `/cgi-bin/luci/` 返回 `HTTP/1.1 403 Forbidden`、`x-luci-login-required: yes` 和含登录表单的 `Qtech - LuCI` HTML。可确认登录前的动态页面已运行，未验证登录后的管理页面。进程快照另显示 uhttpd 配有 `-u /ubus`，本次没有向该 HTTP 路径发请求。

## 升级服务对照与适用范围

基线来宾未列出 MTD 或 UBI 设备。`selfupgrade.lua` 存活，`selfupgrade2.lua` 在启动时调用 `find_mtd_index factory` 得不到分区号，构造设备名时报错。基线 `console.log` 第 766 行起保留了多次错误和调用栈。

```text
/usr/lib/lua/selfupgrade2.lua:144: bad argument #1 to 'format' (integer expected, got string)
```

对照组 `fixture/` 使用相同的内核和样本文件。仅在这次 VM 的启动归档内加入 64 KiB 测试文件、S14 脚本和只读状态采集。在确认没有真实 MTD 后，来宾脚本把一行模拟的 factory 条目放入来宾的 /proc/mtd 视图，让来宾 /dev/mtd0 指向测试文件。两个字段使用合成序列号 `LABB16120000001` 和本地管理的 Wi-Fi MAC `02:54:00:16:12:02`。没有改写原厂 Lua 或 Web 程序。

在来宾内部通过 ubus 只读查询 `wimark.firmware2 status` 和 `wimark.firmware2 info`。返回 `IDLE`、活动版本 `v1.14.0-e` 及上述模拟字段，备用版本为空。可见 `selfupgrade2.lua` 与旧版进程同时存在，未再出现第 144 行报错。参见 `fixture/firmware.txt`、`fixture/ps.txt`、`fixture/console.log`。对照组的主机名和登录页标题变为 `Qtech-1201` 和 `Qtech-1201 - LuCI`，基线则为 `Qtech` 和 `Qtech - LuCI`。两组的首页正文相同。

这些证据可用于验证登录前 Web 页面与升级状态显示的前置条件。模拟文件只提供读取出厂信息的能力。U-Boot 环境、实际 NAND/UBI、备用根分区、无线电和控制器均未复现。不能据此判断镜像写入、分区切换、重启回滚或真实硬件升级是否成功。

### 仍可见的错误

- 样本模块位于 `/lib/modules/5.15.155`，替代内核报告 `kmodloader: no module folders for kernel version 5.15.167 found`。没有强行加载版本不符的模块。
- `Failed to find NVMEM device`，且 /etc/fw_env.config 无法正常使用。升级状态中的启动分区字段不具备真实硬件意义。
- strongSwan 报 `unmet dependency: CUSTOM:kernel-ipsec`，随后 procd 记录了 ipsec 的反复崩溃。wtm 无法建立控制器隧道。cpeagent 对来宾本地 127.0.0.1:1883 的 MQTT 连接被拒绝。进程出现不代表其依赖均可用。

## 日志与复跑

- `run.log` 为宿主机时间、QEMU 和 curl 完整参数、退出结果。`console.log` 为串口原始字节，含多轮状态标记、dmesg 和 logread 回显。部分内核消息会因回显重复出现。`dmesg.log`、`logread.log`、`addr.txt`、`netstat.txt`、`ps.txt`、`board.txt` 直接取自最后一组相应的完整标记，logread 每次最多取 250 行。
- `probes.txt` 合并显示命令、输出和退出码。`*.http` 是每次 curl -i --raw 的原样 stdout，`*.stderr` 保留 stderr。无输出时文件为空。`fixture/` 采用相同结构，另有 `firmware.txt`。
- `commands.sh` 是复跑入口，依赖同目录的 `mkinit.py`、`observe.sh`、`run_vm.py`、`check.py` 和 `input.sha256`。使用 SSH 在服务器执行下列命令。需保留样本、原厂探测工具及服务器上的 Python 环境，通用内核在复跑时从公开地址重新下载并核对。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-12/out/commands.sh'
```

默认依次运行原厂内核测试、通用内核基线、原厂内核未压缩复试和模拟 factory 对照。可传 `--baseline` 省略对照，`--history` 另复现 gzip 和早期超时测试，`--prepare-only` 只解包、识别架构、运行原探测脚本和提取 FIT。新结果写到 `out/replay-日期-时间-PID/`，避免覆盖本次结果。已有 `_work/` 时脚本拒绝覆盖。每轮只启动一个本实验 VM，仅清理本轮进程和临时目录。

## 复核与清理

在 2026-12-28 17:16:16 和 17:20:54（UTC+8）先后结束两台完成启动的来宾，日志里最后的 signal 15 来自本实验父进程主动停止 QEMU。两组各有 6 份 curl 结果。对照组的 `fixture/console.log` 第 1848 行为 rc 末尾标记，第 2018 行为最后一次 IDLE，第 2453 行记录 procd 完成。见 `verification.json` 的逐项核对结果。

已经复查 `pgrep -a qemu-system`，无指向本目录的进程。服务器上其他任务的 QEMU 未操作。见 `qemu.before.txt`、`qemu.after.txt`、`cleanup.txt`。已删除 `_work/` 并复核样本 SHA-256。复跑脚本通过语法检查，实际执行过 `--prepare-only`，记录在 `replay-check.txt`。以上两次完整启动使用了同一组分步命令和配套脚本，未再用整合脚本重复运行所有 VM。

