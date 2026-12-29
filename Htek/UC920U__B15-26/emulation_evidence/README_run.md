# B15-26 固件全系统仿真记录

2026-12-28 在 Tsinghua（主机 manakaao）执行。以下宿主端口只在对应轮次有效，时间以各轮 events.log 的 UTC 为准。来宾调整过时钟，比较启动进度请用 observation.log 中的 /proc/uptime。

## 结论

**部分启动。** 替代内核成功启动原始 ARM 用户空间。原厂启动脚本卡在 UBI 等待。用 tmpfs 代替数据分区后可以进入 SysV 运行级别 5 并跑到 getty，来宾 telnetd 监听 TCP 23。主应用反复超时、重启，未观察到厂商 Web 自行监听 80 或 443，升级流程未验证。

在隔离的兼容性轮次中手动启动固件自带的 BusyBox httpd 并给 CGI 补充 HTTP 头后，首页和原 CGI 生成的 VoIP Login 页面都可通过 GET 读取。详见 [登录页响应](compat-http/content.txt)、[原始报文](compat-wire/response.raw) 与 [正文比对](http_compare.json)。

10 次来宾运行按顺序执行，无重叠。所有本任务 QEMU 均已回收，转发已关闭。未操作其他任务的进程。样本 SHA-256 校验通过，临时工作目录已删除。

## 范围和复现

- 远端目录为 ~/lab_runs/B15-26/。登录命令为 `ssh -o BatchMode=yes Tsinghua`。所有解包、QEMU、ss、curl 都在远端执行。
- 复现命令为 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-26/out/commands.sh'`。脚本按顺序运行各轮，把复测记录放入 out/replay-XXXXXXXX，端口动态分配。需要同一服务器已有的 iotverify 环境、QEMU、libfdt、内核和模块。启动前检查样本 SHA-256，拒绝复用已有的 _work。各轮的 qemu.cmd 保存当次完整参数，单独执行该文件需要先重建已清理的 initramfs。
- 首次排查时逐步增加观察项。重放使用最终版 observe.sh，所以早期轮次也会多打印进程状态、bootlog 与目录列表。各轮的原始日志保留在同名子目录。preliminary.log 记录整理脚本时遇到的两处错误。
- 仿真使用 QEMU 10.2.1、TCG、ARM virt（Cortex-A15，768 MiB），加载服务器的 Debian 6.1.0-50-armmp 内核及匹配的 virtio 模块。固件附带的是 DVF99 设备树和 4.9.221-v2.12-rc2+ uImage。当前 QEMU 机型表没有对应板卡。实际启动路径从替代内核和重建的 initramfs 开始，未运行原板 Bootloader、原厂内核或真实 NAND。
- guest-init.sh 挂载 devtmpfs、proc 和 sysfs，建立 eth0 192.168.0.1/24，启动只读观察脚本后 exec /sbin/init。PID 1 由固件 init.sysvinit 接管，通过原 inittab、rcS、rc 5 进入厂商脚本。来宾 /dev/vport0p1 独立采集 netstat、/proc/net、进程、挂载、设备、系统日志及 dmesg。使用 QEMU user 网络 restrict=on，只转发服务器回环地址上的一个动态 TCP 端口到来宾 80。没有 Telnet 转发或登录。
- 每轮使用独立内存盘，无磁盘回写或宿主目录共享。进程由启动它的 Python 脚本单独终止并等待回收，未按进程名批量结束。所有宿主 HTTP GET 均发给经过 ss 核验的本轮转发端口。不发送升级包或修改配置的请求。

## 解包与自动探测

1. 样本 SHA-256 为 `e873077c388819d6bb97fbca1cf235e530fc3ac8455ccc8488074fb497cf49f5`。7z 解开外层 ZIP，得到 920U/fw920U.rom。ROM 从 0x20 起按每项 30 字节读取两个大端 32 位数及 22 字节文件名。偏移和占用长度以 2 字节为单位，实际文件长度以 file_list 为准。
2. rootfs_dspg.bin 位于 ROM 偏移 6,897,948。跳过 512 字节子头，UBIFS 从 6,898,460 开始，长度 31,870,976 字节，正好 251 × 126,976。binwalk 和 UBIFS 魔数相符。ubi-reader 提取后用 inode 索引核对 2,109 项（含根），未报告坏块。modes.py 为工作副本恢复普通权限，mkinit.py 以原模式、UID 和 GID 构造 newc，不需要在宿主上 chown 或创建设备节点。
3. layout.txt 有完整文件列表、软链接、主程序 file、readelf -h 和 -A。init、BusyBox、voip_daemon、voip、app_dsp 和 content.cgi 均为 32 位小端 ARM，EABI5，soft-float，使用 /lib/ld-linux.so.3。ROM 的 RES_*.zip 实际为 7z 资源包，清单见 resources.txt。
4. 从 ~/IotAgentQemu 按要求运行 emu_boot_probe.py，参数见 probe.sh。工具识别 armel、glibc、bus_mode none、supported_by_substrate true，web_daemon 为空，返回 NoWebDaemon，退出码 1。此次在创建虚拟机前退出，没有 host_port 或 HTTP 响应。工具的提前退出分支只打印 JSON，boot.json 是对 boot.log 验证 JSON 后的逐字节复制。后续手动 QEMU 结果另记于 summary.json。

## 启动对照

所有轮次均使用上述替代内核。表中端口为服务器 127.0.0.1 的临时转发端口，均指向来宾 192.168.0.1:80。主机 ss 的 LISTEN 仅表示 QEMU 已绑定端口。服务是否就绪以**来宾** netstat 和 curl 响应共同判断。

| 日志目录 | 宿主端口 | 相对上一轮的变化和结果 |
|---|---:|---|
| baseline | 45417 | 原始 SysV 脚本，未改变厂商启动逻辑。PID 1 已为 init [5]，rc 5 和 S80hlscript 持续存在。三次采样均无 TCP/UDP 服务。bootlogd 接管了部分控制台输出。 |
| serial | 58509 | 在内存镜像中加入 BOOTLOGD_ENABLE=no。串口确认 UBI 缺失，117 次打印等待消息。 |
| tmpfs | 43647 | 仅在内存镜像替换 S80 的 UBI 挂载段。以 128 MiB tmpfs 模拟 /hlfs，创建 hlcfg 目录并放入 RES 包，未挂入备用根分区。rc 5 运行到 getty，telnetd 监听 TCP 23。voip 运行到 CSS 加载等待。 |
| nocss | 40861 | 加入厂商 cssload.sh 已支持的 disable_css=on。串口确认退出 CSS 初始化，接着出现 Breakpad 转储和 voip 多次重启。 |
| framebuffer | 47809 | 根据 MiniGUI.cfg 尝试 480×320、24 位帧缓冲。设备树缺少地址转换，内核报 No memory resource 和 error -22。 |
| simplefb | 50865 | 为 /chosen 添加地址单元和空 ranges，用最后 4 MiB 内存中的保留区建立 simplefb。内核确认 fb0 注册，来宾有 /dev/fb0。主程序仍产生转储。 |
| romres | 55963 | 把样本中的 RES 包移入日志指向的 /hlfs/rom/。主程序识别类型 926 并进入 RES_OEM926.zip 提取分支。仍有 provision 资源错误和守护进程超时。 |
| compat | 57163 | 在 romres 的基础上额外手动运行固件自带的 BusyBox httpd。此轮单独评价 HTTP 兼容性。 |
| compat-wire | 34299 | 复测同一首页与 CGI，额外保存未经 HTTP 解析的套接字请求和响应。 |
| compat-http | 53165 | 只在 CGI 启动脚本增加 Content-Type 和空行。 |

## 阻塞点和证据

- **原始启动的首个确定阻塞点**在 /etc/rc5.d/S80hlscript 第 16–24 行。serial/console.log 第 212 行出现 `ubiattach: error!: UBI is not present in the system`，之后重复 `ubi1_0 has not been loaded yet`。对应来宾看不到 /dev/ubi* 和 /dev/mtd*，脚本没有等待超时。进入 runlevel 5 本身并不能证明启动脚本已跑完。
- **外设依赖**。tmpfs/console.log 第 642 行为 `/css/cssload.sh: line 28: can't create /sys/bus/platform/devices/8000000.css/load: nonexistent directory`。脚本原本会持续等 state 变为 loaded。nocss 及之后通过内核命令行传给用户态的开关跳过此等待，DSP 功能没有得到模拟。另见键盘、看门狗、SDIO、蓝牙和 ttyUSB0 缺失，原厂无线模块因内核版本不同而报 invalid module format。系统通过 virtio 的 eth0 进行观察。
- **应用初始化**。romres/console.log 第 155、216、219 行可核对 fb0、运行级别和临时分区。第 607、609 行分别记录 OEM926 资源路径和 `extract provision language:-3 image:-3`。第 643–649 行有 CSS 退出、`No voip Timeout`、终止 PID 398 和重新启动。第 808 行有 `Dump path:`。在 nocss 等轮次，固件的 Breakpad 自动尝试上传转储，日志为 `Could not resolve: logs.htek.com (Could not contact DNS servers)` 和 `Breakpad_postFile ret:-1`。网络隔离保持开启。仅凭时序无法把应用异常唯一归因于某个缺失外设。
- **升级状态**。romres/console.log 第 275、295 行有 `readBootEnv rootfs_version_new failed ret:-2`、`read rootfs_partition_new failed!!!`，另有 `Configuration file wrong or corrupted` 和 `Last upgrade rom failed!!!`。这些是仿真启动时读取已有状态的报错。没有真实 U-Boot 环境、主备分区或持久化写入，不能据此判断样本在原机上的升级结果。
- **服务**。romres 的 6 份来宾快照覆盖开机后 17.41–91.43 秒，均仅见 `:::23 LISTEN 289/telnetd`。有 syslogd、klogd、dbus-daemon、inetd、voip_daemon、getty 和间歇出现的 voip 进程。没有观察到 TCP 22、80、443 或 UDP 服务。样本中 /usr/sbin/dropbear 指向缺失的 ./dropbearmulti。存在 mini_httpd.conf（/data、80、`**.cgi`）及页面资源，但未找到同名独立 mini_httpd 可执行文件。七轮未手工启动 Web 的 GET / 均返回 `curl: (56) Recv failure: Connection reset by peer`，HTTP 响应为 0 字节。

## 单独的 HTTP 兼容性验证

三个 compat 系列轮次由观察脚本显式调用固件 /bin/busybox 的 httpd applet。它绑定 192.168.0.1:80，文档目录 /lab/www 只有原始 /data/index.html 的逐字节副本和一个启动原 /data/content.cgi 的小脚本。BusyBox 的 *.cgi 映射交给 /bin/sh 执行此脚本，脚本切换到 /data 并 exec 固件的 ARM CGI 程序。三个轮次均保留原始 CGI 二进制。前两轮保留其输出，第三轮只在包装脚本中补上响应头。compat/console.log 第 259、808–811 行和 compat/netstat.txt 可以核对 httpd 来源、请求和 CGI 启动记录。

- 在 compat 轮次，`GET /` 的原始输出位于 compat/probes.txt，状态为 HTTP/1.0 200 OK。正文 205 字节，SHA-256 为 `517770dd9b1f9efb2ba1ca62f2006767f22daf354f339ea7e0ed2694a0837f87`。这是指向 content.cgi 的框架页。仅验证首页文件可以由附加的 HTTP 服务读取。
- 同一轮的 `GET /content.cgi` 触发了原程序。curl 收到 17 字节状态行后报告 `curl: (8) Header without colon`。该状态行不能证明动态页面可用，详见 compat/content.stderr。
- compat-wire 复现了同一 curl 错误。另用 TCP 套接字发出相同的无参数 GET，保留请求和完整响应于 compat-wire/request.raw 和 response.raw。原始 1,709 字节中，17 字节的 `HTTP/1.0 200 OK\r\n` 后立刻出现 `<html><head>`。没有分隔空行，curl 把 HTML 当成了无效响应头。后续 1,692 字节中含有 `<title>VoIP Login</title>`。
- 在 compat-http 轮次，仅包装脚本在执行 CGI 之前输出 `Content-Type: text/html\r\n\r\n`。脚本见 compat-http/cgi-wrapper.sh。通过 127.0.0.1:53165 转发到来宾 80 后，GET / 和 GET /content.cgi 均为 HTTP/1.0 200 OK，curl 均退出 0。登录页正文与 compat-wire 原始响应中的 1,692 字节 HTML 完全相同，SHA-256 均为 `5ff8ebe9f14bbba69b4995f8df4f1a4d49cfe9284966245fcce8d4191cce4cbc`。比对结果见 http_compare.json。
- 本轮只验证两个 GET。未提交登录表单，未验证样式表、认证后页面或升级接口。文档根仅含首页和 CGI 包装脚本，因此不能将其视为完整 Web 管理界面。原始报文和修改后的报文分别保留。

## 日志索引

- 顶层 console.log、dmesg.log、netstat.txt、ss_host.txt 链接到 romres，保留厂商启动路径的结果。三个 HTTP 兼容性测试各有独立子目录和跨轮汇总。
- 每轮的 console.log 为原始串口，qemu.log 为宿主 QEMU 输出，observation.log 为来宾独立串口，dmesg.log 和 netstat.txt 按标记从中截取，ss_host.txt 仅检查本轮转发端口。S80.patch（适用时）为厂商脚本在内存镜像中的差异。
- 各轮 probes.txt、probes.stderr 分别是 GET / 的 curl 原始标准输出和标准错误。空文件代表未收到 HTTP 字节。content.* 为首页引用的 GET /content.cgi。顶层 probes.txt 按轮次拼接并标注输出流。events.log 给出时间、PID、转发关系、curl 命令、退出码和进程回收状态。summary.json 含快照、响应长度及首页比对结果。
- environment.txt、machines.txt、startup.txt、rom.txt、layout.txt、binwalk.txt、resources.txt 和 unpack.log 用于核对环境、镜像与启动依赖。recheck.log 记录第二次独立解包的比对结果。sample.sha256、sample_check.txt 和 cleanup.txt 用于核对样本与清理状态。
