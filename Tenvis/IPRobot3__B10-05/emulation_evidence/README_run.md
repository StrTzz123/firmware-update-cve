# B10-05 固件 QEMU 仿真记录

**结论：部分启动。** ARM 虚拟机进入 Linux 用户态，运行了样本自带的 `/mnt/mtd/ipc/run`。`ipc_server` 反复在 PTZ 初始化阶段退出，电机占位实验又停在媒体 SDK 初始化。未观察到原厂 HTTP、RTSP 或 ONVIF 监听。可重复读取恢复出的 HTML 和 JS，尚无法验证原厂动态页面、视频或升级流程。

实验在 `ssh -o BatchMode=yes Tsinghua` 连接的 Linux 主机 `manakaao` 上完成。目录为 `~/lab_runs/B10-05/`，日期采用服务器时间 2026-12-29（UTC+8）。以下相对路径均从 `out/` 起算。主结果是 04:30:27–04:31:21 的原脚本复测。

## 实测网络

客机 `lo` 为 `127.0.0.1/8`，`eth0` 为 `10.0.2.15/24`，MAC 为 `52:54:00:12:34:56`。使用 QEMU 用户网络 `restrict=on,ipv6=off`，宿主只向自身回环地址转发。原脚本调用的 `udhcpc -h` 与补入的 BusyBox 不兼容，客机保留了实验初设的 IPv4 地址，路由表仅有直连网段。配置文件中的 `192.168.1.88` 没有用作本次探测地址。

| 观察对象 | 本次主运行 | 证据 |
|---|---|---|
| mDNS | `mdns` 占用 UDP `0.0.0.0:5353` 和临时端口 `0.0.0.0:56209` | `netstat.txt` 的三次快照，`console.log` 中 PID 319 的 socket inode 10166 和 10162 分别对应 14E9 和 DB91 |
| HTTP | `127.0.0.1:54847 → 10.0.2.15:80`。早、晚两次 `GET /` 均重置，正文及响应头共 0 字节 | `early-host-ss.txt`、`late-host-ss.txt`、`probes.txt` |
| ONVIF | `127.0.0.1:54275 → 10.0.2.15:8080`。两次 `GET /` 均重置。延时启动的 `onvif` 进程报登录设备失败 | `console.log` 第 690、842–843 行，`probes.txt` |
| RTSP / RTP | 配置写有 554 和 6600。三次快照无对应绑定，也没有 TCP LISTEN | `layout.txt`、`netstat.txt` |

`ss` 中两个 TCP 监听的进程是 QEMU。客机启动后约 10、35、49 秒分别执行 `netstat -lntu`，并用 `/proc/net` 和进程 fd 核对。动态端口只在对应轮次存活。原厂探测均为 `curl: (56) Recv failure: Connection reset by peer`。每个 `*.http` 是 `curl -i --raw` 的原始 stdout，零字节文件也保留，`*.stderr` 为对应错误。`probes.txt` 汇总时间、命令、stdout、stderr 和退出码。

## 样本与启动链

1. `sample.fw` 长 4,633,561 字节。`7z` 列表和解包均报 `Unexpected end of archive`，另有 `ERROR: Data Error : mnt/mtd/ipc/web/plugin.exe`。未找到 ZIP 中央目录。按本地文件头核对，识别出 15 个目录，200 个文件的大小与 CRC 均通过验证，另有一个截断文件。`plugin.exe` 的压缩数据尚缺 1,320,009 字节，输出 589,204 字节，声明解压大小 1,910,472 字节。该文件已从客机副本排除。无法推断截断之后是否还有其他条目。
2. 恢复出的树只有 `mnt/mtd`，未见原厂内核、`/sbin/init`、`/bin/sh` 或基础运行库。`ipc_server` 和 `onvif` 各为一层独立 ZIP，均通过 `unzip -t`。内层 ELF 为 32 位 ARM、小端、EABI5、FA626TE / ARMv5TE，解释器为 `/lib/ld-linux.so.3`。`layout.txt` 收录文件列表、`file`、`readelf -h -A -d`、启动脚本和相关配置。详见 `archive.txt`、`extract.log`、`crc.txt` 和 `sample.sha256`。
3. 按指定命令从 `~/IotAgentQemu` 对 `_work/rootfs` 执行 `emu_boot_probe.py --probe "GET /"`。工具在常规 bin、sbin 和 lib 位置未识别到架构，返回 `arch=unknown`、`web_daemon=""`、`outcome=UnsupportedArch`，退出码 1。未创建 VM、未分配 host_port，也没有发出请求。工具在写 `--json` 前提前返回，`boot.json` 是对 `boot.log` 中有效 JSON 的逐字节复制。此结果与后面的手工 QEMU 启动分开记录。
4. 使用服务器的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和相应 virtio 模块，结合临时 initramfs 启动 `qemu-system-arm` 10.2.1，virt / Cortex-A15 / 384 MiB / 单核 TCG。Debian armel BusyBox、glibc、libgcc、libssl1.0.0 和诊断用 strace 只解到工作目录，未安装到宿主。下载地址、版本及哈希见 `packages.sh`、`packages.log`、`debs.sha256`。未改写原厂脚本、配置或 ELF 内容。为客机副本恢复可执行权限，`run` 在客机内自行解出两个程序。
5. `console.log` 保留串口原文，`dmesg.log` 取自串口中标记的内核输出段，可能夹有同期进程输出。`runtime.txt` 记录运行库和内核，`qemu.cmd`、`qemu.log`、`vm.json` 分别记录实际参数、宿主 QEMU 输出和本轮元数据。`qemu_exit=0` 表示虚拟机按计划关机。

## 卡点与分轮诊断

- **原脚本**。`console.log` 第 275–277 行显示 `motor.ko` 要求 `2.6.28 preempt mod_unload ARMv5`，当前是 `6.1.0-50-armmp` ARMv7，累计 37 条 `invalid module format`。还记录到 `/dev/i2c-0`、音频节点、`config_priv.ini` 等缺失，以及 `load_media` 直接访问板级寄存器时的 `Bus error`。第 395–396 行为 `HI_PTZ_Motor_Init(motor_init): failed!` 和 `workthread: ptz init failed!`。随后 `ipc_server stop` 反复出现。`platform.sh` 延时启动 ONVIF，报 `onvif: login dev failed! handle=0`。
- **`motor/`**。只在客机将 `/dev/motor` 链至 `/dev/null`。`motor/console.log` 第 396–405 行先出现 `workthread: ptz init succeed.`，继而出现 `HI_Media_SDKInit: HI_SDK_Init() error!`、`HI_Media_Init: init sdk failed!`、`HI_Websvr_Init: init media failed!` 和 `workthread: websvr start failed!`。占位设备没有提供真实云台操作。
- **`media/` 与 `focus/`**。分别检查普通占位文件和设备打开错误，均未产生原厂 HTTP 响应。`media/devices.log` 有电机 ioctl 返回 `ENOTTY`，`focus/devices.log` 有 `/dev/encript`、`/dev/reset`、`/dev/light` 打开返回 `ENOENT`。这些是筛选后的串口片段，包含交错输出。多项硬件依赖缺失，现有证据不足以将 SDK 错误归因于单个节点。没有模拟认证或改写校验逻辑。
- **`first/`**。保留首次原脚本启动记录。该轮 BusyBox 不支持 `netstat -p`，错误原文在 `first/netstat.txt`。主运行已改用 `netstat -lntu` 和 fd 对照。各轮均串行执行，详见 `verify.txt`。

## 独立静态页面验证

`static/` 仅在另一轮虚拟机用 BusyBox httpd 托管恢复的 `/mnt/mtd/ipc/web`，经 `127.0.0.1:41547 → 10.0.2.15:8081` 请求。该轮没有启动厂商程序。三次 GET 均为 HTTP 200，正文逐字节匹配恢复文件。`/` 对应空的 `index.html`，`/mainpage.html` 为 33,819 字节，`/ip3js/systemupdate.js` 为 1,317 字节。原始响应见 `static/*.http`，正文哈希见 `verify.txt`。这只能确认文件可读取以及 QEMU 转发可用。没有执行升级、提交表单或验证动态接口。进一步做端到端兼容性测试需补齐原厂根文件系统、匹配的内核和板级设备支持，或使用对应硬件。

## 复现与清理

从本机连接服务器后，运行下列第一条可复现主启动和诊断，第二条只复现静态验证。脚本默认依次执行 `stock motor media focus static`，也接受其中一个模式。每轮自动关机，重新运行时会创建 `out/replay_时间_PID/` 保存新结果。需能从服务器下载 `packages.sh` 所列软件包。原始 `qemu.cmd` 引用的临时镜像已清理，`commands.sh` 会重建。

~~~sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-05/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-05/out/commands.sh static'
~~~

`commands.sh` 调用 `prepare.sh`、`packages.sh`、`build.sh`、`guest-init.sh`（打包入客机）、`vm.py` 和 `verify.py`。第一次单跑 static 的结果检查误读了不存在的主运行文件，保留 `replay.initial.log`。修正后从空工作目录重跑通过，结果见 `replay.log` 及 `replay_20261229_043529_2416478/verify.txt`。`pgrep.before.txt` 和 `pgrep.final.txt` 是宿主全体 QEMU 的原始快照，仅核对本任务标记与 PID。其他作业未操作。最终检查见 `cleanup.txt`。
