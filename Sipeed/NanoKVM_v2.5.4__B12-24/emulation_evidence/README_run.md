# B12-24 固件 QEMU 启动记录

**启动到固件登录提示，Web 首页可用，板级功能未完整恢复。** 使用 Debian RISC-V 通用内核、固件自带的通用 musl、静态 ash 及无视频兼容库。最后一轮从全新磁盘快照启动，原版 /sbin/init 进入运行级别 3，原版 rcS 和 S95nanokvm 自动拉起 NanoKVM-Server。没有手动拉起第二个服务器。运行中 /tmp/server/NanoKVM-Server 与镜像原文件的 SHA-256 一致。

## 最后一轮的实测结果

- 服务器仅转发 `127.0.0.1:56309 → 10.0.2.15:80`，来宾 eth0 为 10.0.2.15/24，虚拟 USB 网卡 usb0 为 10.1.0.1/24。转发随虚拟机停止而关闭。
- `GET /` 返回 `HTTP/1.1 200 OK`，类型为 text/html，页面标题 NanoKVM。正文 1,236 字节，与解包的 `/kvmapp/server/web/index.html` 逐字节相同。完整响应含 HTTP 头共 1,466 字节。详见 `http-auto.json`。
- 只请求了首页。未执行登录、升级、上传、视频采集或外设操作，无法据此判断升级或视频功能是否可用。

| 来宾进程 | 本地端口 | 说明 |
| --- | --- | --- |
| NanoKVM-Server（PID 615） | TCP 80 | 无视频模式，curl 验证成功 |
| ssdpd | TCP 1901，UDP 1900 | 仅观察到监听 |
| udhcpd | UDP 67 | 绑定 usb0 |
| ntpd | UDP 123 | 含 eth0、usb0、回环等地址 |
| avahi-daemon | UDP 5353 | mDNS |

其余临时 UDP 端口见 `netstat.txt`。未观察到 TCP 22、443 或 8080 的监听，启动脚本打印 `SSH does not start`。

## 限制与原库对照

原厂内核未能在 virt 上显示 Linux 启动输出。固件内置 soph 等模块面向 5.10.4-tag-，在通用内核上报告 `invalid module format`。原视频库试验中 NanoKVM-Server 在加载硬件相关库后收到 SIGSEGV，同一来宾的首次首页请求被重置。使用实验视频库后，同一份服务程序在同一来宾监听 80，两次请求成功，见 `vm-runtime.json` 和 `http-runtime.json`。

模拟环境仍缺少 CVI 专用设备、真实 I²C、视频输入、SD 卡扩容和 Wi-Fi 等条件。即便 Web 正常，kvm_system 仍报告 signal 11。最后一轮 USB gadget 已能在虚拟控制器枚举，但应用持续记录 `invalid mode flag: 0x0612`。未确认该错误与 kvm_system 崩溃的因果关系。

## 样本与解包

2026-12-28 在 Tsinghua 远端 Linux 的 `~/lab_runs/B12-24` 运行，使用普通用户权限。样本 SHA-256 为 `ef0cb08086cb4e0cb03d73c69e7d53b94bbed74be061b55b13768f1916a0f057`。XZ 解压后大小为 1,644,167,680 字节。MBR 分区以 512 字节为单位。

| 分区 | 起始扇区 | 扇区数 | 内容 |
| --- | ---: | ---: | --- |
| 1 | 1 | 65,536 | FAT 启动分区，含 `fip.bin`、`boot.sd`、`ver` 等 9 个文件 |
| 2 | 65,537 | 3,145,728 | ext4，卷标 rootfs，Buildroot 2023.11.2，`/kvmapp/version` 为 2.5.4 |

`layout.txt` 包含分区信息、主程序的 file、readelf -h/-A、动态依赖和解包目录清单。目录条目依次是类型、权限、字节数、路径和可选的链接目标。rootfs 共 32,242 项，含根目录。非特权 debugfs rdump 产生 31,204 条变更属主失败的警告，原样见 `root-extract.log`。未见其他解包错误。目录副本用于清点和运行探测工具，QEMU 直接读取解压的磁盘并采用临时写时复制快照，保留原始文件属主。启动顺序、原始 inode 和模块版本见 `details.txt`。

## 启动过程

1. 使用指定 Python 和 IotAgentQemu 工作目录运行 `emu_boot_probe.py --rootfs … --probe "GET /"`。识别为 `em_243`（RISC-V）、musl，返回 `UnsupportedArch`，退出码 1。此分支在创建虚拟机和写入 JSON 文件前退出，故将标准输出 `boot.log` 校验为 JSON 后原样复制到 `boot.json`。这一步没有 host_port 或 HTTP 响应。
2. 从启动分区的 U-Boot FIT 提取 kernel-1，原厂 Linux 5.10.4-tag-，见 `kernel.txt` 和 `vendor.config`。QEMU 10.2.1 使用 virt、thead-c906、OpenSBI、1 核、512 MiB。22 秒后 timeout 返回 124。`console-vendor.log` 只看到 OpenSBI 交接信息，未见 Linux 内核输出，不能据此确定内核停止的指令。配置启用了 SOC_THEAD，未启用 SOC_VIRT、VIRTIO_MENU 和 SERIAL_OF_PLATFORM，即使进入内核也缺少本次 VirtIO 块设备支持。没有仿真板载启动 ROM 或 FIP。
3. 服务器没有现成的 RISC-V 通用内核可供该工具选用。从清华 Debian 镜像下载 riscv64 版 linux-image-6.12.117+deb13-riscv64 和 busybox-static，按 trixie 软件包索引的 SHA-256 校验，仅解到工作目录。用 `modules.py`、`init`、`report` 构建小型 initramfs。QEMU 使用 TCG、virt、thead-c906、1 核、1 GiB、VirtIO 块设备和网卡。启用受限用户网络，仅将来宾 80/TCP 转发至服务器 127.0.0.1 随机端口。首次挂载 /dev/vda2 成功。原始 BusyBox 和 /sbin/init 在固件的 `ld-musl-riscv64v0p7_xthead.so.1` 偏移 0x1c748 均触发 SIGILL，PID 1 退出后 kernel panic。`runtime.txt` 记录相应的 vsetvli 指令和各加载器的架构属性。`console-virt.log` 保留原文。QEMU 在 -no-reboot 下正常退出，进程退出码 0 不能作为启动成功的证据。
4. 兼容启动时仅在来宾中将固件自带的 `ld-musl-riscv64xthead.so.1` 绑定到 v0p7 加载器路径，保留原始应用、init、rcS 和 S 开头的启动脚本。将 /dev/mmcblk0p1 链接至 /dev/vda1，以便挂载启动分区，没有提供整张可扩容的 SD 卡。在磁盘快照中追加一条运行级别 3 的一次性采集任务。它通过串口报告进程、网卡、路由和套接字，无需远程登录。采集器使用独立的静态 BusyBox，ss 和 netstat 取自固件。

   这一轮 `console-compat.log` 中固件 BusyBox 返回 0，init 输出 `INIT: No inittab.d directory found` 后未见继续启动。120 秒时仍未进入采集阶段。127.0.0.1:34881 虽有 QEMU 监听，两次请求分别在 5 秒和 7 秒时超时，均无响应字节。最后一行只是最后可见信息，不能单独证明缺少目录导致停滞。

5. 改为绑定固件自己的通用 `ld-musl-riscv64.so.1` 到 v0p7 路径，设置文件描述符上限 1024、禁用 core dump，增加早期进程采集。观察到原版 init 进入运行级别 3、rcS 启动 S01fs。虚拟机内 10.22、25.63 和 60.89 秒的三个样本均显示 rcS 等待 S01fs，S01fs 一直处于运行状态。此前已经报告找不到 /dev/mmcblk0 和 /dev/mmcblk0p3、exFAT 格式化失败。对 127.0.0.1:46765 的 GET / 在 4 秒后超时。确认该虚拟机使用本任务磁盘后，向它发送 SIGTERM 提前结束本轮。详见 `console-scalar.log`、`early-scalar.log`、`host-ss-scalar.txt`。本轮手动探测不计入 `vm-scalar.json` 的自动探测数组。

6. 在一次性快照中仅将 /usr/bin/sh 符号链接指向静态 BusyBox ash，继续执行原版脚本。这一次 S01fs 在报告同样的 SD 卡错误后返回，rcS 一直运行到 S95nanokvm，出现登录提示和采集标记。观察到 ssdpd、ntpd、avahi-daemon。S10uuid 读取板载 eFuse 和 base_uid 失败，未获得新 MAC，网卡处于 DOWN 状态。NanoKVM-Server 与 kvm_system 都收到 SIGSEGV。两次 GET / 超时。详见带 `-ash` 后缀的日志。该轮 ss 正常，附加的 BusyBox netstat 不支持 -p，后面的轮次改用 -lntu。

7. 在 initramfs 中提前启用 eth0，将两条 T-Head 硬浮点加载器路径都绑定到同一个通用 musl。原厂 udhcpc 收到 10.0.2.15 租约，但两次 ip addr 采集均未显示 eth0 的 IPv4 地址。两个应用的 SIGSEGV 仍然存在。第一次使用 strace 时工具报告 `invalid system call 'access'`，没有成功重启服务，后续改用 openat 和 faccessat。该轮原文保存在 `console-net.log` 等文件中。
8. 在快照中追加 `S94b12net`，在固件的 `S95nanokvm` 之前给 eth0 配置 10.0.2.15/24。保留固件程序及其原库进行第一轮服务启动，随后执行 `report-web`。先以原库采样并请求首页。如服务已退出，则带文件打开诊断再启动一次。如依旧未运行，再仅为一个进程将 LD_LIBRARY_PATH 指向来宾 /b12/video，运行同一份 /tmp/server/NanoKVM-Server。该目录仅有实验用 libkvm.so，仅提供服务所引用的 9 个视频相关入口，不生成视频帧。此步骤与原生视频库试验分开，源码和导出符号见 `video_unavailable.c` 与 `video-build.log`。认证、HTTP 处理和前端文件均未替换。

   `console-web.log` 中已经能看到 eth0 地址。服务原库重试的跟踪显示 libstdc++、libgcc_s 和 libatomic 均在 /lib 找到，最后可见文件调用是 `openat(AT_FDCWD, "/dev/i2c-4", O_RDWR|O_LARGEFILE) = -1 ENOENT`，随后收到 SIGSEGV，返回 139。此顺序与板级硬件依赖有关，但不足以确定唯一根因。第一次单独尝试无视频库时，服务启动期仍退出，返回地址位于 frame_dummy。该版本没有带入原视频库依赖的 libgcc_s。三次 curl 都返回 56，响应均为空。
9. 使用相同的启动配置，在实验库的 NEEDED 中保留固件自带的 libgcc_s.so.1，见 `video-runtime.log`。再次从全新快照依次测试原库与无视频模式。每次均先启动原厂脚本，实验库只用于服务已退出后的独立测试进程。

   本轮转发端口 54907，第一份原库响应 0 字节，curl 返回 56。原库重试再次收到 SIGSEGV。切换无视频库后同一来宾中的 PID 662 监听 TCP 80，两次 GET / 均为 200，响应正文与固件首页相同。该轮尚无 USB gadget，应用反复报告找不到 bcdDevice。

10. 最终自动启动试验使用新的磁盘快照，加入 libcomposite、虚拟 USB 控制器 dummy_hcd、RNDIS、HID、ACM 和 mass storage 等内核模块，未连接宿主机 USB。进入原厂 init 前将实验库在来宾内绑定到 `/kvmapp/server/dl_lib/libkvm.so`，原版 S95nanokvm 复制到 /tmp 并启动。此轮不再执行手动服务重试。串口显示 USB 枚举为 NanoKVM、控制器为 dummy_udc.0。服务实际加载的 /tmp/server/dl_lib/libkvm.so 与无视频库的 SHA-256 相同。自动启动后约 40.1 和 60.3 秒完成两次首页探测，每次均得到相同的 1,236 字节正文。Web 试验通过，系统仍属于部分硬件兼容。见 `result.json`、`vm-auto.json` 与 `console-auto.log`。


## 日志与复现

- `boot.json`、`boot.log`、`boot.rc` 只表示用户指定的探测工具结果。手工 QEMU 的命令、进程号、时间、转发端口、curl 状态和停止方式分别保存在 `vm-*.json` 中。各轮使用不同的回环端口。
- `console.log`、`state.txt`、`netstat.txt`、`host-ss.txt`、`probes.txt` 对应最后一次手工启动。`console.log` 合并完整串口和 QEMU 标准错误，含内核、rcS、采集标记和退出原文。state 与 netstat 按出现顺序保留对应标记间的原始字节。host-ss 仅查询当前转发端口，不能用来判断来宾服务是否正常。
- 对应各轮的 `response序号-轮次.http` 是 curl -i --raw 标准输出，`curl序号-轮次.log` 是其详细标准错误。零字节文件表示未收到 HTTP 数据或对应采集阶段未到达。文件名中的 virt、compat、scalar、ash、net、web、runtime 分别对应上述手工通用内核试验。进程退出与证据采集由 `run_vm.py` 管理。
- 复现实验使用 `ssh -o BatchMode=yes Tsinghua`，在远端执行 `cd ~/lab_runs/B12-24 && bash out/commands.sh`。请保留同目录下各辅助脚本和源码。脚本会覆盖同名运行日志，重新下载指定版本的两个 deb 包，按顺序运行各轮并在结束时清理。镜像站如已滚动删除相关版本，需要使用 SHA-256 相同的存档。原始运行中的人工提前探测、提前停止和回环端口可能与重放不同。本文记录本次实测值。
- `qemu.before`、`qemu.after` 用于核对本任务的 QEMU 进程。`integrity.txt` 记录样本 SHA-256 复核与清理结果。未对其他工作目录的进程执行停止操作。所有转发仅供运行时本机使用。
- 只复现最后一轮可执行 `bash out/commands.sh --web-only`，该选项仍完成解包、样本校验和原始工具识别，跳过前面手工启动失败的各轮。它与默认模式一样会在完成采集后关闭来宾。命令文件通过了 bash 语法检查，本次逐步运行了各实验段，未另行重放整份脚本。

## 关键证据行号

下列行号对应本次原始串口文件。重跑时内核和应用输出可能交错。
- `console-virt.log` 第 295 行，`BusyBox rc=132`
- `console-virt.log` 第 314 行，`Kernel panic`
- `console-runtime.log` 第 794 行，`/dev/i2c-4", O_RDWR`
- `console-runtime.log` 第 772 行，`native repeat rc=139`
- `console-runtime.log` 第 798 行，`no-video PID=`
- `console-runtime.log` 第 816、965 行，`PHASE video-unavailable`
- `console.log` 第 304 行，`Entering runlevel: 3`
- `console.log` 第 411 行，`Product: NanoKVM`
- `console.log` 第 569 行，`Ensure eth0 address`
- `console.log` 第 581 行，`login:`
- `console.log` 第 587 行，`unhandled signal 11`
- `console.log` 第 620 行，`Verify S95nanokvm`
- `console.log` 第 628、802 行，`PHASE automatic-no-video`
- `console.log` 第 761、936 行，`users:(("NanoKVM-Server"`
- `console.log` 第 957 行，`[B12] DONE`
