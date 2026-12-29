# B09-22 固件 QEMU 实测记录

2026-12-28（UTC），通过 `ssh -o BatchMode=yes Tsinghua` 在远程 Linux 的 `~/lab_runs/B09-22/` 执行。下文文件名均相对 `out/`。

**结论**　DS07P-LP 3.1.0.0.4.27 的原版 `ix3000` 在 ARM 全系统虚拟机中运行，Web 入口可以返回 Digest 认证挑战。使用通用内核和临时 initramfs。原厂内核在所试机型上没有串口输出，原板启动、登录后的页面和升级写入均未验证。所有虚拟机均已退出，文中转发端口只在对应测试期间有效。

## 结果与证据

| 轮次 | 实测结果 | 对应文件 |
| --- | --- | --- |
| 指定工具 | 识别 armel，libc 为 unknown，web_daemon 为空，outcome 为 NoWebDaemon，退出码 1。未分配 host_port，未发出 HTTP 请求 | boot.log、boot.exit、boot.json |
| vendor | 去掉 uImage 的 64 字节头，保留原始 ARM zImage 和附带的设备树。QEMU virt、Cortex-A7、512 MiB、无网卡，只打包样本文件作 initramfs。等待 18 秒后 timeout 返回 124，串口文件 0 字节 | vendor/argv.txt、status、qemu.log、console.log |
| arm01 | Debian Linux 6.1.0-50-armmp 和原版主程序启动，127.0.0.1:53541 转发至 10.0.2.15:80。前两次连接重置，随后三次 HTTP 401。BusyBox 不支持 netstat -p，且预设 vport0p1 未出现，诊断退回串口，独立 netstat.txt 为空 | arm01/ 下的原始日志、启动脚本和 status.json |
| arm02 | 修正采集方式，补齐临时配置目录和 ifconfig、route 路径。127.0.0.1:52389 转发至 10.0.2.15:80。HTTP 结果可重复。来宾运行约 58 秒后按计划关机，QEMU 返回 0 | arm02/、result.json、events.txt、ports.tsv |

`boot.json` 保留指定工具的结果。工具在 NoWebDaemon 分支提前返回，只打印 JSON。脚本确认 stdout 是有效 JSON 后从合并日志逐字节复制到 boot.json。**手动启动的结果见 result.json**。工具查找常规独立 Web 程序，串口则显示 WebServerProcess 由 ix3000 启动。

## 解包与架构

- sample.fw 共 40,664,992 字节。运行前后 SHA-256 一致，见 sample.sha256 与 cleanup.txt。原包内 readme.txt 要求按 part1、part2、part3 顺序通过 Web 更新。本次按此顺序读取文件表，无上传操作。
- 7z 解开 ZIP，三个 UDX 分别有 23、24、9 条记录。unpack.py 对该样本按 64 字节头、256 字节表项读取相对表项偏移 128 的长度和 132 的数据偏移（小端）。校验总长、连续性、路径及边界。每包末尾另有 64 字节未解析。14 条空记录只列名，未推定其语义。42 条有数据的记录和三个 tar 的成员共得到 333 个文件，其中 web/en 下 288 个文件。
- layout.txt 保存原始文件表、还原路径、file 及 readelf 输出。usr/ix3000 来自 usr/ix3000.tar，ELF32 小端 ARMv7、Cortex-A7、EABI5 soft-float，解释器 /lib/ld-linux.so.3。build.log 中原文件和临时根目录内副本的 SHA-256 均为 `58d5906a691e81daee937d0115eaf7583ae169925f63df7e3c12edbefec89469`。未改动主程序。
- 样本是升级组件集合。原包缺少 init、/bin/sh、动态加载器和基础库。usr/kernel.img 标为 Linux 4.9.37，设备树指向 Hisilicon HI3516CV500 DEMO Board。machines.txt 中没有对应机型。硬件和设备树差异是原厂内核无输出的可能原因，空串口无法确定具体停机点。即便进入用户态，仅凭此包仍缺原厂启动文件。

## 仿真条件

QEMU 10.2.1 TCG，arm02 用 virt,highmem=off、Cortex-A7 双核、512 MiB，内核和 virtio 模块取自服务器 `~/datasets/kernels/arm_virt/`。将补充文件置于独立的 _work/guest，打成 newc initramfs，/lab/init 挂载伪文件系统、加载模块、设置网络，再在 /usr 下启动 ./ix3000。进程输出与内核日志共用 ttyAMA0。未接入宿主块设备。仅使用 restrict=on 的用户态虚拟网络，只有来宾 TCP 80 转发到服务器回环地址。没有为其他服务配置转发。

Debian armel 的静态 BusyBox、glibc、libgcc、libstdc++ 和兼容库 libssl1.0.0 通过 HTTPS 下载后在 _work 内解包，未安装到宿主系统。包地址、版本及本次文件哈希见 packages.urls、packages.sha256。旧版库仅供隔离仿真使用。guest-init.sh 和 build.sh 记录所有补充项。内存中的 /config/param 和 /config/onvif 在关机后丢弃。

## 网络与 HTTP 证据

arm02 的 eth0 获得 10.0.2.15/24，lo 为 127.0.0.1。netstat.txt 包含 7 次采样、进程表、接口、套接字与 /proc/net 原文。ports.tsv 用同次采样的套接字 inode 对应到 ix3000（来宾 PID 123）的文件描述符。最后一次采样时来宾已运行 57.79 秒。

| 来宾端口 | 观察与验证范围 |
| --- | --- |
| TCP 80 | 22.88 秒的采样已显示 LISTEN。串口报告 HTTP 和 ONVIF 共用此端口。仅对 HTTP 根路径做了请求 |
| TCP 5000 | 确认 LISTEN，应用层协议未验证 |
| TCP 5555 | 13.56 秒的采样已显示 LISTEN。串口报告 UPnP HTTP |
| UDP 1900、3702、5000、5353、8815、59123、59125、60403 | 均观察到 ix3000 持有的绑定。60403 绑定在 10.0.2.15，其余绑定在 0.0.0.0。未逐项验证协议或端口稳定性 |
| TCP 554 | 日志出现 startRtspServer rtspPort=554，所有采样均未见该端口 LISTEN |

一次 /proc/net/udp 采样还出现 36950，未能和同一轮的进程描述符对应，未计入 ix3000 服务。进程、netstat、/proc 采样顺序执行，时间有细微差异。

宿主使用 curl 直接访问回环转发，发出未认证的 HTTP/1.1 `GET /`。相对于 arm02 的 QEMU 启动时间，11.91 和 22.09 秒时 curl 返回 56，原文为 `Recv failure: Connection reset by peer`。32.29、42.53、52.72 秒时分别收到 452 字节的 `HTTP/1.1 401 Unauthorized`、`WWW-Authenticate: Digest`，Server 为 `IPCamera-Webs/2.5.0 PeerSec-OpenSSL/3.1.3-OPEN`。首次成功采样时间只是服务就绪时间的上界。串口的 Web 界面版本为 2.1.3.8(20230703)。未尝试认证或提交固件。包内有 web/en/login.asp、web/en/sysupgrade.asp 等资源，其文件路径不能证明 HTTP 路由可用。

顶层 console.log、netstat.txt、probes.txt 是 arm02 对应文件的逐字节副本。probes.txt 按次拼接每次 curl 的 stderr 和 stdout，分开的原始流见 arm02/getN.stderr 与 getN.stdout。status.json 记录每条 curl 命令、时间、退出码、字节数及 QEMU 的 PID 和退出状态。events.txt 中的数字对应 console.log 行号，适合跳过反复出现的音频错误。

## 仍受限的环节

- 启动时配置文件不存在，日志显示 `load default parameters`。随后可在临时目录写入 myparams，无法验证设备原配置和重启后持久性。
- console.log 第 291 行记录 `SS_MTD_WriteLinuxKernel: unable to open mtd device, error 2 No such file or directory`。这是主程序启动时自行尝试的操作。虚拟机没有原板 MTD 分区，未观察到成功刷写。升级兼容性仍需在有对应 Flash 布局的环境中另行验证。
- 第 224、239、357、371 行等出现缺少 /komod/hi_osal.ko、传感器类型不支持、无法打开 /dev/ai 和音频编码设备等错误。网络服务在这些错误后仍启动。音视频、GPIO、看门狗和原板驱动功能未验证。
- 还观察到 /myapp/openssl 路径缺失及外部时间同步失败。未连接外部服务做功能测试。

## 复现与清理

在 Tsinghua 的 `~/lab_runs/B09-22/` 目录执行以下命令。默认复现会创建单独的 out/replay-*/out/ 目录，按顺序执行指定工具、vendor、arm01、arm02。需要现有 QEMU、内核和下载源可用。端口自动分配。脚本会清理该轮临时文件，保留日志。

```bash
bash out/commands.sh --verify        # 校验本次样本及记录，不启动 VM
bash out/commands.sh --prepare-only  # 检查解包、工具、依赖与镜像构建
bash out/commands.sh                 # 按上述顺序复现
```

本次各轮实际命令保存在 vendor/argv.txt、arm01/argv.txt、arm02/argv.txt 及各自状态文件。已单独运行复现脚本的准备流程，见 preflight.log。原厂内核轮次由 timeout 回收，两轮通用内核均记录 Power down。pgrep -a qemu-system 已核对，本任务无残留，其他任务只记录 PID 和程序名。_work 已删除，见 qemu.after、cleanup.txt。
