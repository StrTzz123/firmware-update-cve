# B13-20 相机固件 QEMU 启动记录

2026-12-28 在 Tsinghua 服务器上运行，宿主日志按服务器时区 UTC+08:00 记录。所有命令都从 `~/lab_runs/B13-20/` 开始。下文文件名相对于 `out/`。

**6.17.02 与 6.16.05 均可启动到原厂用户空间，Web 仅在固件自动进入安全模式后可用。** 换用 Debian ARM 内核后，原厂 BusyBox、启动脚本和服务运行起来了。普通模式的 `aistreamer` 在 ISP 设备报错后退出。固件的监控脚本随后自动启动 `aistreamer ERROR_LOOP 0`。首页和错误模式登录页可用于页面加载测试。没有验证正常登录、图像采集、视频流、升级写入或重启后的持久化。

## 观测结果

| 版本及轮次 | 宿主回环端口 → 来宾 TCP 80 | 观测 |
| --- | --- | --- |
| 6.17.02 短测 `baseline/` | 44259 | 第 12.56、29.60 秒均被重置。只看短测会错过后续恢复。 |
| 6.17.02 主测 `./` | 38517 | 第 99.80 秒仍重置，第 112.88、125.92 秒两次 GET / 均为 200。第 125.96 秒 GET /login.html 为 200。 |
| 6.17.02 退出码复核 `diagnostic/` | 52235 | 普通模式退出码 1，见 `diagnostic/console.log` 第 505–518 行。 |
| 6.16.05 对照试验 `older/` | 37567 | 普通模式退出码 1。第 120.42、133.47 秒 GET / 为 200，第 133.52 秒 GET /login.html 为 200。 |

时间是从各轮 QEMU 启动到 curl 完成的宿主单调时钟差值。首次成功只限定了就绪时间的上界。固件重设了来宾时间，HTTP Date 标为 2012 年。对齐事件请看 `main-run.log`、`older-run.log` 和串口中的 `/proc/uptime`。

### 6.17.02 主测

| 来宾套接字 | 进程及主测 PID | 证据 |
| --- | --- | --- |
| TCP 80、443 | aistreamer 697 | 仅在安全模式的快照中出现。80 实测可用，443 只确认监听，未做 TLS 握手。 |
| TCP 10302 | dropbear 335 | IPv4 和 IPv6 均监听。 |
| TCP 20189 | SysMnd 350 | IPv4 监听，串口也报告这个端口。 |
| UDP 68 | wan_daemon 273 | DHCP 客户端绑定。 |

`eth0` 使用 10.0.2.15/24，`lo` 使用 127.0.0.1。仅转发 HTTP 到服务器的 127.0.0.1，QEMU 用户网络启用了 `restrict=on`。来宾 BusyBox 的 netstat 不支持 `-p`，主测使用 `netstat -lntue`，并按 `/proc/<pid>/fd` 中的 socket 编号关联 `/proc/net/{tcp,tcp6,udp,udp6}`。主测第 6 次延时采样见 `console.log` 第 1381 行起。配置中的 RTSP 7070 未见监听。宿主 `ss-host.txt` 只能证明 QEMU 绑定了转发端口。

- GET / 的 `root6.http`、`root7.http` 返回 `HTTP/1.1 200 OK`，Server 为 `Httpd v1.0 05may2008`。正文均为 11,465 字节，与固件 `/WebUI/index.html` 逐字节一致。
- GET /login.html 的 `login.http` 正文为 4,268 字节，逐字节匹配 `/WebUI/login_err_mode.html`。常规 `login.html` 长 10,849 字节。不能从状态码 200 推断常规管理功能可用。
- 请求均为无凭据的只读 GET。未提交表单、上传固件或操作实体闪存。未在宿主启动替代 Web 服务。

### 6.16.05 对照

`older/console.log` 第 604–618 行同样显示 ISP 设备打开失败和退出码 1。第 1471 行进入安全模式，第 1578 行记录 `aistreamer ERROR_LOOP 0`。此时 HTTP 和 HTTPS 端口由 PID 706 持有，其余端口归属与 6.17.02 相同。两个首页响应正文均与本版 `index.html` 的 11,444 字节一致，登录页同样匹配 `login_err_mode.html`。两个版本分别从干净的内存文件系统启动，没有执行跨版本升级。

## 启动经过和故障定位

1. `sample.fw` 为 ZIP，内含两个 gzip tar 格式的 .upg。按随包说明，6.16.05 是部分旧设备的过渡版本，6.17.02 是目标版本。各自的 `bootpImage.ub` 为 ARM uImage。两个 ARM zImage 起点均为十进制 196，内核 gzip 流起点 13073。6.16.05、6.17.02 的 ramdisk gzip 流分别从 1626224、1626232 开始，解压后均为 35,651,584 字节的 ext2。用 `debugfs rdump` 只读导出。非特权导出时恢复属主失败的原文在 `*-debugfs.log`，打包 newc 时统一设置为 0:0。
2. `layout.txt` 给出两版文件树、链接及主程序的 file、readelf -h/-A 和 NEEDED。主程序为小端 32 位 ARM EABI5，`aistreamer` 标注 ARM926EJ-S / v5TEJ，动态加载器为 `/lib/ld-linux.so.3`。两版先运行指定探测器，均识别为 armel/glibc，outcome 为 `NoWebDaemon`，返回码 1。没有进入虚拟机启动步骤，没有 host_port 或响应。该分支在写 --json 前返回，`boot.json` 是通过 JSON 校验后从 `boot.log` 原样复制的输出。6.16.05 的对应记录在 `older/`。
3. 单独试启 6.17.02 原厂 Linux 2.6.29.1 zImage 和原始压缩 ext2 ramdisk。QEMU 10.2.1 的 virt 机型 12 秒内未见来宾串口输出，timeout 返回 124。原内核包含 ACTi A1 与 ttyAM 字符串，`machines.txt` 无对应板型。板型或早期串口不兼容是可能原因，无法凭静默定位到具体内核指令。见 `native-info.txt`、`native-console.log`。
4. 采用 QEMU ARM virt、Cortex-A15、单核 TCG、512 MiB RAM 和服务器已有的 `6.1.0-50-armmp` 内核。将解包副本打成 initramfs，`/init` 链接到固件自己的 `/sbin/init`。仅在副本里把 ttyAM0 改为 ttyAMA0，用 devtmpfs 替代 mdev，装载匹配的 virtio_mmio、failover、net_failover、virtio_net 模块并初始化网络。主测保留原厂 rcS、service、streaming 和监控脚本。诊断及旧版轮次用子 shell 记录普通启动的退出码，改动见 `*-streaming.diff`。没有替换固件 ELF 或强制进入安全模式。
5. `console.log` 第 190 行进入 init。第 217–228 行附近显示 MTD 和 U-Boot 环境缺失、JFFS2 配置区挂载失败，自动回退到 D11.conf。看门狗工具出现 Bus error。板级模块 a1_shamm、ISP、a1_cap 等的版本标记为 `2.6.29.1 mod_unload ARMv5`，与当前内核不兼容，加载报 `invalid module format`。还观察到 iptables 表不可用。
6. 第 465 行普通模式 AIStreamer 启动。第 605–618 行显示 `Err: open /dev/ISP`、`ISP device node not open (E_DEVNODE)`。独立复核中程序紧接着返回 1。设备和驱动缺失是正常启动的主要障碍，无法排除其他板级依赖。来宾自检连接 127.0.0.1:80 连续七次被拒绝。第 1312 行记录 `No http response from aistreamer`，第 1370 行记录 `enter safe mode`，第 1480 行显示 `/usr/sbin/aistreamer ERROR_LOOP 0`。结束前仍无 `/MainEventLoopRun`。

## 证据和复现

- `archive.txt`、`binwalk.txt`、`images.txt`、`*-tar.txt`、`*-ext2.txt`、`layout.txt`、`startup.txt` 保留归档结构、文件清单、架构和启动脚本关键行。样本及替换内核的校验值见 `sample.sha256`、`kernel.sha256`。
- 每轮的 `qemu.cmd` 记录实际命令行，`console.log` 为原始串口及 QEMU 标准错误，`netstat.txt` 是串口对应区段的逐字节摘录。`probes.txt` 按时间保存 curl 命令和原始结果，另有 `*.http` 和 `*.stderr` 分别保存标准输出和错误。失败请求的标准输出可为空。`observed.json` 为采样、进程归属和响应正文校验索引。
- 在服务器上运行 `cd ~/lab_runs/B13-20 && bash out/commands.sh` 可从原样本重新解包并按顺序重跑。脚本会新建 `out/replay-时间戳-PID/`，端口动态分配，保留本轮记录。需要现有的 iotverify 环境、IotAgentQemu 和 arm_virt 内核目录。各轮的 `qemu.cmd` 依赖临时镜像，清理后应从 `commands.sh` 开始。
- 各轮仅启动一个本任务的 QEMU，未挂载宿主磁盘或共享目录。结束时只终止本轮进程并等待回收。服务器上有独立的 MIPS 任务，未操作这些进程。进程检查记录对无关任务仅保留 PID 和程序名。最终样本复核、目录清理和进程检查见 `cleanup.txt`。

