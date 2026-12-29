# B02-26 固件全系统仿真记录

2026-12-28 在 Tsinghua 远端执行。路径为 `~/lab_runs/B02-26/`，本文中相对文件名均在 `out/` 下。时间按 UTC 记录，串口方括号时间和 `/proc/uptime` 为客体开机后的秒数。

## 结论

**系统启动至运行级别 3 和串口登录提示，NVR 主应用未能常驻，Web 未就绪。** 原厂内核和原厂根镜像可直接搭配启动。客体内观察到 `ClusterDCS` 的 TCP 5005 和 `portmap` 的 TCP/UDP 111。另行启动 `upgraded` 后确认 TCP 3800。未执行实际升级。

主要阻塞在视频显示初始化。日志指向 Intel i915、DRM 和 VA-API 设备依赖。即使 EFI 帧缓冲可用，当前虚拟硬件也没有可用的 i915 图形设备。未验证具备对应硬件后 Web 是否一定会启动。

## 样本和解包

- `sample.fw` 大小为 100,538,597 字节，头部标识为 `DHI73.210.0000.0 / dahua / NVR6000 / Eng`。主程序自报 `3.210.0000.0 BuildDate 2017-07-11 13:44:06`。
- SHA-256 为 `1b9d82918a84b245f2b9a9d4f403d55f753019df8d0dc01f43dbe73f45dc9abc`。抽取前后核对一致。
- `binwalk.txt` 记录扫描结果。`extract.py` 按容器头中的小端偏移和长度顺序切出三段，检查边界、连续性和总长度，逐段哈希在 `sections.txt`。未执行包尾脚本。

| 偏移 | 字节数 | 原目标路径 | 用途 |
|---|---:|---|---|
| 0x3bc | 6,503,088 | `/mnt/dom_bin/bzImage` | 直接用作 QEMU 内核，另解出 vmlinux 核对 ELF |
| 0x633e6c | 94,034,248 | `/mnt/dom_bin/svr_image.gz` | 启动时作为原厂 initrd，列目录时先逐字节取反再解 gzip |
| 0x5fe17b4 | 305 | `/tmp/extended_script.sh` | 产品匹配脚本 |

原始第二段开头为 `e0 74 f7`，直接测试报 `not in gzip format`，详见 `gzip-test.log` 和 `7z.log`。取反后是 `1f 8b 08`，解压得 268,435,456 字节的 ext2。用只读 `debugfs rdump` 导出 3,183 个普通文件、305 个符号链接和 204 个目录（含根目录），清单和 `file`、`readelf -h` 见 `layout.txt`。普通用户无法恢复归属，`rdump.log` 的 3,387 条警告均为更改所有者失败。`verification.txt` 记录了直接从 ext2 读取并与导出文件逐字节核对的六项结果。QEMU 启动使用磁盘镜像，保留原文件系统元数据。

内核为 Linux 4.2.0 x86-64，小端。主程序 `/usr/local/bin/Challenge`、`ClusterDCS`、`upgraded`、BusyBox 是 x86-64，`/sbin/init.sysvinit` 和 `/bin/bash` 是 i386，用户态使用两套 ABI。`/mnt/web/index.htm` 为 18,301 字节，文件存在只证明打包了静态页面。

## 指定探测工具

已先读 `emu_boot_probe.py`，再从 `~/IotAgentQemu` 按指定参数调用。退出码为 1，`arch=x86_64`、`libc=["glibc"]`、`web_daemon=""`、`outcome=UnsupportedArch`。该分支在分配端口、发出 HTTP 和写 `--json` 前返回。`boot.log` 是原始输出，`boot.json` 是校验可解析后原样复制的 stdout，`boot.exit` 是退出码。后续 QEMU 结果单独记在 `runs.json`，未混入工具结果。

## 原厂启动和设备

QEMU 10.2.1，KVM，Q35，4 vCPU，3 GiB RAM。直接引导固件内核和 initrd，未模拟实体机的引导器。依据 `/etc/init.d/rcS` 制作 513 MiB AHCI 临时磁盘，两个各 256 MiB 的 ext3 分区标记为 `dom_bin` 和 `dom_data`。前者含原厂内核和根镜像，后者起初为空。QEMU 用 `snapshot=on`，各轮之间不保留客体写入。没有使用真实设备配置或接入物理磁盘。

- `factory/console.log` 第 370、376、381 行显示 ext2 已挂载、SysV init 2.86 启动及 NVR6000 机型。第 396、401 行显示 sda1 和 sda2 已挂载，第 664 行进入运行级别 3，第 763–768 行出现欢迎语和 `Storage login:`。没有尝试登录。
- 第 617、646 行有 `device has no hwid!` 和 `insmod: can't read '/lib/modules/4.2.0/fpga_pci.ko': No such file or directory`。驱动选择默认 NVR 资源。另有无声卡、前面板看门狗和 RAID 无阵列等提示。它们没有阻止进入运行级别 3。
- 客体两块 Intel 82576 网卡分别接独立的 PCIe 根端口。`eth0` 为 `192.168.1.108/24`，`eth1` 为 `192.168.1.106/24`，`lo` 为 `127.0.0.1`。两块网卡均使用受限的 QEMU 用户网络。只有 eth0 设置了 80 和 443 的回环转发，eth1 所在的独立虚拟后端是 `192.168.2.0/24`，没有测试该网卡的外部连通性。

## 排查顺序和结果

| 轮次 | 配置 | 原始证据及结果 |
|---|---|---|
| `baseline` | 两块 igb 自动分配槽位 | `qemu.log` 报 `PCI: slot 18 function 0 not available for igbvf`，QEMU 未进入客体 |
| `stock` | igb 设为同一 PCI 槽位的两个功能 | `console.log` 包含 `igb_probe`、`__pci_set_master` 和 `Kernel panic - not syncing: Fatal exception` |
| `pcie` | 加 PCIe 根端口，传入取反后可直接解压的普通 gzip | 网卡初始化推进，但报 `RAMDISK: Couldn't find valid RAM disk image starting at 0.`，随后 `VFS: Unable to mount root fs on unknown-block(1,0)`。记录 panic 后提前收尾 |
| `factory` | 两个独立根端口，直接传包中原始 `svr_image.gz` | `RAMDISK: gzip image found at block 0`，原厂 SysV 启动链运行，75 秒内两轮 Web 请求均无响应正文 |
| `observe` | 在 ext2 副本放入 `/labinit`，打开 `sonia_boot_print` | 启动后台采集后 `exec /sbin/init`。应用版本行出现 6 次，进程未稳定运行，7 次采样均未出现 80 或 443 |
| `display` | 增加 QEMU VGA、Intel HDA，临时关闭三个输出 | 识别 HDA，`/sys/class/drm` 只有版本信息，`ls: /dev/dri: No such file or directory`，DRM 断言复现 |
| `graphics` | 在上一轮基础上，客体内将缺失的 `/dev/dri/card0` 指向 `/dev/null` | 仅作无 GPU 情况的对照。VA-API 的 i965 初始化仍失败，流程走到 `DECODE: Create ... DONE`，随后 `dhssm_display_common.c:1262` 要求三个输出中启用两个。约第 55 秒另行启动升级服务 |
| `fallback` | 恢复原厂 VGA 和 HDMI-A-1 两路输出，保留空设备对照 | `open /mnt/dom_bin/grub/grub.conf error`、`open /dev/i915_gpu failed!`、`ParseMode_x86 failed. mode=-1`，接着 `dhssm_display_common.c:1305` 报帧缓冲断言 `fb > 0` |
| `efi` | 在 `fallback` 基础上使用 OVMF 和附带显示参数的临时 DOM | 原厂内核建立 `/dev/fb0`，读取双输出参数，但仍有 `drmOpen open failed.`，客体内核记录了 6 次 `Challenge` 段错误 |
| `control` | EFI 和临时 DOM 相同，原厂根文件系统副本仅增加 `/labinit` 采集脚本 | 不修改原厂应用、显示配置或启动日志开关，不创建空设备，也不手工启动升级服务。结果见 `control/diagnostics.log` 和 `control/netstat.txt` |

`dom-video.sh` 依据 `/etc/display.conf` 合成临时 `/mnt/dom_bin/grub/grub.conf`，供应用读取显示参数，内容见 `dom-video.log`。仍由 QEMU 直接加载内核。OVMF 来自服务器已有的 `/usr/share/ovmf/OVMF.fd`。`efi/console.log` 第 312 行记载 `fb0: EFI VGA frame buffer device`，第 1900 和 1913 行附近可见应用错误。空设备仅用于判断程序能否降级，不能执行 GPU 操作。

原厂 `/etc/init.d/sonia` 后台拉起 `/usr/local/bin/Challenge` 后就返回，`[ ok ]` 不能说明 Web 已可用。`observe/console.log` 第 1215 行紧随 VA-API 初始化，首轮错误原文如下。

```text
Challenge: dri2_util.c:278: isDRI2Connected: Assertion `g_drm_dev_fd >= 0' failed.
```

同一轮第 1124、1576、2019、2462、2906、3349 行出现不同的应用进程号，符合 `sonia_dog.sh` 最多重启五次的逻辑。客体开机 55.65、71.69、91.75 秒的进程快照均未见 `Challenge`。诊断仅在临时副本上运行，原始样本、内核和应用程序二进制均未打补丁。

## 客体服务与探测

| 来源 | 客体内实测 | 说明 |
|---|---|---|
| `observe/netstat.txt` | `0.0.0.0:5005/tcp` | `ClusterDCS`，PID 2234 |
| 同上 | `0.0.0.0:111/tcp`、`0.0.0.0:111/udp` | `portmap`，PID 1923 |
| `graphics/diagnostics.log` 第 797–809、985 行 | `0.0.0.0:3800/tcp` | 仅在额外执行 `/etc/init.d/upgrade-server start` 后出现，进程为 `upgraded`，PID 4196。在 71.30、91.36 秒的快照持续可见 |

`/etc/autorun_nvr.conf` 未启用独立的升级服务。此次仅确认独立进程及监听状态，未将 3800 转发到宿主机，未发升级请求或执行刷写。其余进程如 `hotspare`、`iscsid`、`syslogd`、`klogd`、`mdadm`、`getty` 可见于进程快照，进程存在本身不表明有 TCP 或 UDP 监听。

对照轮 `control` 保留了原厂应用日志开关。6 次客体快照覆盖开机后 15.18 至 69.52 秒，均只见 TCP 5005 和 TCP/UDP 111。整个实验共获得 40 次客体监听快照，其中仅手动启动升级服务后的 2 次出现 TCP 3800。

## HTTP 记录

`factory/host-ss.txt` 仅显示 QEMU 在远端主机 127.0.0.1 绑定的转发。两轮请求分别在 QEMU 启动后约 20 秒和 63 秒发出，目标是 `eth0`，使用 `Host: 192.168.1.108`，不使用代理。结果如下。

| 原厂轮回环转发 | 请求 | 结果 |
|---|---|---|
| `127.0.0.1:50587 → 192.168.1.108:80` | HTTP/1.1 `GET /` | `curl: (56) Recv failure: Connection reset by peer` |
| `127.0.0.1:45585 → 192.168.1.108:443` | HTTPS 根路径 | `curl: (35) Send failure: Broken pipe`，在 TLS 握手阶段中断 |

两次 HTTP 均没有状态行、响应头或正文。HTTPS 没能建立 TLS 会话。7 轮到达登录提示的实验共发起 28 次探测， `curl` 标准输出均为 0 字节，未确认任何可用 HTTP 接口。没有使用额外 Web 服务器来提供静态页面。

## 文件索引和复现

- 顶层 `console.log`、`host-ss.txt`、`probes.txt` 来自 `factory`，`console-application.log`、`netstat.txt`、`diagnostics.log` 来自 `observe`。其他轮次请看同名目录。`all-probes.txt` 与 `all-netstat.txt` 按轮次合并，便于比较。
- 每轮保留 `qemu.cmd`、`qemu.log`、`vm.json`、`console.log`（ttyS0）和 `diagnostics.log`（ttyS1）。未开始启动或未加入采集脚本时对应日志可能为空。串口原始日志保留颜色、回车和内核与应用交错输出。行号以 LF 分行计算。
- 每个完成探测的目录中，`probes.txt` 依次记录命令、原始 stderr、原始 stdout、退出码与长度。最后一次各端口的两个流另存成 `80.trace`、`80.response`、`443.trace`、`443.response`。空文件表示未收到响应。汇总见 `summary.txt` 和 `runs.json`，其中 `ports` 按客体端口映射到宿主端口，启动前失败的轮次仅表示计划值。`exit` 是 QEMU 进程退出码，不能据此判定客体就绪。
- `startup.txt` 收录原始启动脚本及配置，`environment.txt` 记录版本。`commands.sh` 调用同目录下的解包、清单、磁盘构建、采集和 QEMU 脚本。首次执行在实验目录直接进行，重跑则使用临时子目录，将输出写入新的 `out/replay-*`，以免覆盖本次日志。每轮回环端口动态分配，未固定复用上表数值。
- 使用以下命令在 Tsinghua 服务器复现，默认运行原厂、应用诊断、EFI 和 EFI 对照。增加参数 `all` 可顺序复现包括早期失败及手动启动升级服务的各轮。参数 `unpack` 仅解包并运行指定工具。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-26/out/commands.sh'
```

## 核验

`verify-run.py` 对照原始日志核验启动顺序、客体网络、宿主转发归属和 curl 结果，输出见 `checks.txt`。已额外运行一次 `bash out/commands.sh unpack`，重跑的分段清单、binwalk 扫描、六项文件核验结果与首次一致。工具仍返回 `UnsupportedArch`，见 `replay-check.txt` 和 `replay-20261228T151236Z-QxqarK/`。完整启动各轮均按表中顺序实际执行过，未再次批量重放 `all`。

## 运行边界和清理

全程一次只运行一个本任务的虚拟机。只使用实验目录内的临时文件和虚拟磁盘。诊断脚本通过第二串口直接输出，不依赖交互式登录。脚本依次等待 QEMU 退出并回收子进程。结束时以 `pgrep -a qemu-system` 检查进程，按本任务的路径和实例名过滤，不记录其他任务的命令行，不终止其他任务。临时目录已删除，清理和校验记录见 `cleanup.txt`。所有端口均为运行期间的观测值。

