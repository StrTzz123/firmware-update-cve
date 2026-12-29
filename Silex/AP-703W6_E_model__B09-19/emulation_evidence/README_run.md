# AP-703W6 E 2.2.0 的 QEMU 启动记录

**有线模式下，固件启动进度达到 10/10，Web 登录表单正常返回。** 2026-12-28 在清华服务器运行 5 轮独立的 AArch64 全系统仿真。最终一轮使用通用 Debian ARM64 内核、固件自带的 OpenWrt 用户空间和临时板级配置。出厂 AP 模式最后观测到 9/10。IPQ 无线硬件和闪存未复现，无法据此确认无线、升级写入或重启后的持久化行为。只访问公开页面，未提交登录、上传或升级请求。

## 最终一轮 pass5

- 运行时间为 19:43:31 至 19:45:55 UTC，宿主 PID 1823781。来宾启动后约 4.65 秒看到固件 init 控制台，81.70 秒进入 procd init 阶段。来宾快照首次看到网桥、HTTP 监听和启动进度 10 的时间分别为 104.38、114.97、126.61 秒。快照有采样间隔。进度由原有 `/lib/sxfunctions/lateinit_action.sh` 写入，采集脚本只读进度。
- 固件建立 `br-lan`，成员为 `eth0` 和 `eth1`。来宾原地址为 `192.168.0.10/24`，采集脚本给网桥加上 `10.0.2.15/24` 供 QEMU 转发。第二网卡连接隔离的虚拟 hub，因此 qemu.log 的 hub 未接入宿主网络警告符合预期。实际 Web 路径为 `127.0.0.1:34461 → 10.0.2.15:80`，已随进程退出关闭。
- `/sbin/procd` 为 PID 1。`/usr/sbin/lighttpd -D -f /etc/lighttpd/lighttpd.conf` 为来宾 PID 3419，配置校验 `-tt` 返回 0。配置链接指向 `/etc/lighttpd/AP-703W6_Em/lighttpd.conf`，文档目录为 `/usr/share/www_ap703w6em`，动态页面由固件配置的 `/usr/sbin/sxcgi` 处理。

| GET 路径 | HTTP | 正文字节 | 实测结果 |
| --- | ---: | ---: | --- |
| `/` | 200 | 702 | 三次正文一致。lighttpd/1.4.54 返回 HTML，以 JavaScript 导向登录页，无 HTTP 3xx。 |
| `/login.htm?lang=eng` | 200 | 5559 | 含 Welcome to AP-703W6 E model、登录表单、Ver 2.2.0 和虚拟 MAC，无先前的 CGI 错误。 |
| `/main.js?lang=eng` | 200 | 21502 | 正文长度与响应头一致。 |
| `/css/main.css` | 200 | 14801 | 与样本文件逐字节相同。 |
| `/css/login.css` | 200 | 5624 | 与样本文件逐字节相同。 |

### 来宾监听

来自 `netstat.txt` 中最后一份完整的 BusyBox `netstat -lntup` 快照。宿主 `host-ss.txt` 只检查本次 QEMU 的回环转发端口。没有对其他监听端口发请求。

| 进程 | TCP | UDP |
| --- | --- | --- |
| lighttpd | 80 | — |
| dropbear | 22（IPv4 和 IPv6） | — |
| telnetd | 23（显示为 `:::23`） | — |
| sxdcpd | 57322 | — |
| sx_smpd | 60000 | 60000 |
| jcpd | — | 19540、19541、49235 |
| snmpd | — | 161 |

## 样本和环境

全部操作在 Tsinghua 的 `~/lab_runs/B09-19/` 完成，时间以各轮 `run.log` 的 UTC 为准。样本为 Silex AP-703W6 E model 2.2.0，内部版本文件的机型族为 `SX-ND-7350W6`，构建号 `2605210647-b8c6dbe`。ZIP 内有 `AP-703W6_Em.bin` 和日文升级指南。SHA-256 见 `sample.sha256`。

- `7z` 展开外层 ZIP。直接扫描内层文件时，`binwalk.txt` 没有识别出分区，`7z` 返回 `Can not open the file as archive`。按 VUP 的记录顺序、地址、长度和 sum16 校验重组，63,905 条数据记录均通过。详见 `archive.txt`、`records.log`、`ubi.txt` 和 `layout.txt`。
- 地址 `0x002a0000` 的独立 ELF 是 ARM32。实际用户空间位于 `0x00800000` 的 UBI 中，含 FIT 内核、`ubi_rootfs` 和无数据块的 `rootfs_data`。`0x03c00000` 的 UBI 含独立 Wi-Fi 固件卷。两个文件系统实际为 SquashFS 4.0 / XZ，UBI Reader 输出的扩展名为 `.ubifs`。
- 根文件系统包含 2600 个普通文件、479 个软链接、217 个目录。非特权 `unsquashfs` 返回 2，仅因无法在宿主创建字符设备 `/dev/console`。`extract.log` 保留原文。启动时用原文件权限另行展开到私有目录，将设备节点 5,1 直接加入 initramfs，来宾挂载 devtmpfs。清单中 SquashFS 原始权限与最初按 umask 077 解出的宿主文件权限有区别。
- `file` 和 `readelf -h` 确认 `/sbin/init`、`/sbin/procd`、BusyBox、lighttpd、sxcgi 均为 AArch64 ELF64 小端，动态解释器为 `/lib/ld-musl-aarch64.so.1`。原系统为 OpenWrt Chaos Calmer 15.05.1，目标 `ipq/ipq807x_64`，FIT 标明 Linux 4.4.60 和 qcom-ipq807x-hkxx 设备树。
- 指定的 `emu_boot_probe.py` 检出 `aarch64`、`uci`、`/usr/sbin/lighttpd`，以 `UnsupportedArch` 退出，退出码 1。该分支在创建 VM 和写入 `--json` 之前返回，故无 host_port 或 HTTP 结果。`boot.log` 是合并的原始输出，`boot.json` 是其逐字节副本。`manual-boot.json` 单独记录手工启动结果。
- 现有本地内核目录没有适合该用户空间的 ARM64 virt 内核。通过 [Debian Bookworm ARM64 安装镜像目录](https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images/netboot/debian-installer/arm64/) 下载 linux 和 initrd.gz，与同目录树 SHA256SUMS 核对。使用 6.1.0-50-arm64 内核及匹配的 VirtIO 等模块，Debian 的 BusyBox 和加载器仅用于加载模块。版本、下载和校验结果见 `versions.txt`、`kernel.log`、`debian.sha256`。未尝试直接在 virt 上运行 IPQ 专用 FIT。
- QEMU 10.2.1 使用 TCG、virt、两个 Cortex-A53 vCPU、768 MiB 内存。无宿主磁盘或目录共享。每轮新建 RAM 根文件系统，`/lab/init` 准备设备及诊断后 exec 固件自带的 `/init`，随后由固件 `/sbin/init`、`/etc/preinit`、`procd` 和 `/etc/rc.d` 启动服务。保留出厂 Web 二进制、配置模板、页面和 CGI。网络为 `restrict=on` 的用户态网络，只将来宾 TCP 80 转发到远端宿主 127.0.0.1 的一个临时端口。其他端口只从来宾 netstat 观测。

## 分轮结果

| 轮次 | 宿主回环端口 | 处理和结果 |
| --- | ---: | --- |
| pass1 | 41861 | 未补机型，`GET_MACHINE: No such file or directory`。进入 procd，配置链接指到了 `/etc/lighttpd//lighttpd.conf` 自身，未见 80 监听。curl 56，连接被重置。该轮诊断输出与串口合流，详见 console.log。 |
| pass2 | 52137 | 提前填入机型，读取闪存仍报 `Failed to load config`。已有机型使 LoadConfig 进入 FailSafe 等待，快照显示 `/etc/preinit` 和 `sleep 60`。curl 56。 |
| pass3 | 50791 | 保留空闪存首次启动流程，在 LoadConfig 返回后用原厂 sxromconf 写入内存 system.dat 的机型与系列。固件选中 AP-703W6_Em 的配置，启动 lighttpd。首页 200，登录页虽为 200，正文却有 `CGI error tag:macaddr`。另见 ethaddr 和证书生成错误。 |
| pass4 | 53129 | 用 RAM 文件承载仅含虚拟网卡地址的 U-Boot 环境。最早一次查询因锁目录未建立而失败，后续已生成证书。单网卡下未见 br-lan，登录页仍报相同错误。AP 模式的启动进度最后为 9，串口有 `WLAN init ops failed`，来宾还在运行 lateinit_action.sh。 |
| pass5 | 34461 | 为两块 VirtIO 网卡加载 bridge、8021q 及依赖模块，建立密闭的虚拟局域网。预建锁目录供 fw_printenv 读取 MAC。在 sxInit 后用原厂 sxconf 选择 Wired only，启动进度达到 10，登录页正文通过验证。 |

## 兼容处理和剩余错误

`board-late` 和 `board-wired` 仅在来宾内存中的启动脚本各插入一个调用。读取空闪存后建立临时的 4096 字节 system.dat，再调用 sxromconf 写入机型 AP-703W6_Em 和系列 SX-ND-7350W6。提供的 U-Boot 环境只含本次网卡的 `ethaddr`。默认配置载入后、生成 OpenWrt 网络配置前调用 `sxconf -w 'Wired only' NETWORK_MODE`。串口记录了模式切换，未直接改写进度或 Web 响应。第五轮网桥由固件创建，未触发采集脚本的备用建桥分支。这一轮同时调整了网桥与网络模式，不能单独归因于其中一项。

`console.log` 保留了 `Failed to load config`、`ubiformat: error!: cannot get MTD information`、`Error: Could not store, ret -2`。QEMU virt 没有原板 MTD，ROM 配置无法持久化。串口中 `Firmware Update  -> 2.2.0 [OK]` 出现在空配置初始化阶段，不能当作完成升级的证据。原 Linux 4.4.60 的部分 ebtables、sxuptp 模块在通用内核下报 `module PLT section(s) missing`。无线初始化仍报 `WLAN init ops failed`，未搭建真实射频环境。Web 验证以 curl 返回的响应为限，没有用浏览器执行 JavaScript。

## 复现与证据

在客户端执行以下命令，默认重跑有线模式，参数 `all` 顺序运行五轮。需要相同的清华服务器工具链和 Debian 镜像网络访问。每次使用新的回环端口，重跑日志进入 `out/replay-*`，保留本次原始记录。若 Debian 的 current 链接发生变化，脚本会另存本次校验和并提示差异。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-19/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-19/out/commands.sh all'
```

- `commands.sh` 汇总了解包、探测、构建和清理命令。首轮工具由 `~/IotAgentQemu` 目录运行。原始工作目录位于 `~/lab_runs/B09-19/_work/`，复现脚本使用其下独立子目录避免覆盖既有证据。`rebuild-check.log` 记录重建后主要文件的字节比对。
- `pass1/` 至 `pass5/` 中的 `cmd.txt` 是当轮完整 QEMU 命令，`run.log` 记录启动和回收，`qemu.log` 为宿主输出。每轮结束由管理进程发送 SIGTERM 并 wait 回收。前四轮根据日志手动触发停止，重放时用近似时间窗口。最后一轮由 `one.sh` 检测进度并自动采样和关闭。
- `console.log`、`guest.log`、`probes.txt`、`curl.stderr`、`host-ss.txt` 是 pass5 的原始副本。`last-snapshot.log`、`netstat.txt` 按标记截取自来宾诊断通道。进程采集中对部分配置类命令省略参数。额外 HTTP 响应及请求跟踪在 `pass5/*.http` 和 `pass5/*.stderr`。`validation.txt` 和 `manual-boot.json` 给出时间线、长度与哈希校验。
- `cleanup.txt` 记录结束时进程检查和原样本 SHA-256 复验。服务器有其他任务的 QEMU，只按本次 VM 名及路径筛选，未终止其他进程。
