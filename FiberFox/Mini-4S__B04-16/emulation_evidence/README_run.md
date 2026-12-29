# B04-16 固件 QEMU 全系统仿真记录

**结果为部分启动。** 服务器的 ARM 通用内核可以执行原包的 BusyBox `/init`、`/etc/inittab` 和 `/etc/init.d/rcS`，并进入串口 shell。原厂内核未进入可见的 Linux 启动阶段。固件主程序未持续运行，按原脚本启动时未观察到 TCP 或 UDP 监听。工具另行拉起 BusyBox httpd 后，`GET /` 返回 404。未验证出可用的 Web 页面或升级接口，未提交升级请求。

所有操作均经 `ssh -o BatchMode=yes Tsinghua` 在远程 Linux 主机的 `~/lab_runs/B04-16` 执行。服务器时间为 2026-12-28 至 12-29（UTC+08:00）。下列路径相对 `out/`。原始日志保留了串口换行、终端颜色和报错。端口是各次运行时分配的临时端口，关机后不再转发。

## 网络结果与证据

| 运行 | 主机 127.0.0.1 端口 → 来宾 192.168.0.1 端口 | 观察 | 原始证据 |
|---|---|---|---|
| 按指定命令首跑 | 37901 → 80，37121 → 443，33517 → 8080 | armel / glibc，34.839 秒。程序退出码 0，JSON 为 `BootFail`，`ready=false`。最终 GET 返回 HTTP/1.0 404，响应 231 字节，正文 124 字节 | `boot.json`、`boot.log`、`boot.exit` |
| 同一小工具复测 | 41867 → 80，43191 → 443，41663 → 8080 | 两次早期 curl 超时，第三次收到 404 | `recheck/ss.txt`、`recheck/get-1.txt` 至 `get-3.txt`、`recheck/boot.json` |
| 工具内补采来宾状态 | 46511 → 80，33445 → 443，36227 → 8080 | netstat 仅见 `:::80 LISTEN 165/httpd`，ps 显示 `/usr/sbin/httpd`。经 IPv4 转发的 curl 返回 404。443 和 8080 只有转发配置，来宾未监听 | `observed/{ps.txt,netstat.txt,ifconfig.txt,ss.txt,probes.txt,dmesg.log,boot.json}` |
| 通用内核与原始启动脚本 | 43615 → 80 | 接网前后均无 TCP/UDP 监听。主机 ss 显示 QEMU 接受连接，curl 发送 GET 后连接被重置，退出码 56，无 HTTP 状态行 | `before-network.txt`、`netstat.txt`、`ss.txt`、`probes.txt`、`late.txt` |
| 应用复测及帧缓冲试验 | 40095、34323、43863 分别转发到 80 | 三次均重置连接，约 32 秒时再次检查，仍未见来宾监听 | `diag/`、`fb/`、`fb-root/` 中的 `events.log`、`probes.txt`、`late.txt` |

首次在工具完成启动前手动运行的 curl 也超时了，见 `harness-ss.txt`、`harness-curl.txt` 和 `harness-curl.exit`。随后同一轮工具已取得 404。工具给出的判定原文为 `HTTP 404 is not an accepted readiness status`。一次复测的 SSH 传输会话断开，重连后核对到 `recheck/finished`、退出码 0、完整 JSON 和 curl 记录。补采使用 `observe.py` 在进程内继承原工具的运行类，在 boot 返回后、关闭 VM 前读取状态。原始小工具及其首跑日志均未改动。

`/usr/sbin/httpd` 和 `/sbin/httpd` 都指向 BusyBox。固件 rcS 未启动 httpd。在根文件系统和资源包按常见网页文件名检查时只匹配到两个 httpd 链接，详见 `environment.txt`。这与 404 一致，无法据此断言设备在真实硬件上没有其他接口。本次 HTTP 检查仅访问了 `GET /`，Host 为 `192.168.0.1`。

## 包结构和启动链

- `sample.fw` 为 ZIP，含 `F9_sw_D19.bin` 和 `res.zip`。SHA-256 为 `35a886a6d3d920b3b19c354ce94116c8f9a56a860a5e2445176496c784a7d4b9`。两层 ZIP 读取时校验 CRC，uImage 头及数据 CRC 均通过。`unzip.log` 和 `binwalk.log` 保留初查输出。
- `unpack.py` 从包头后按 6 个小端长度字段分段，校验各段尾部长度并去掉长度和版本信息。偏移均相对内部 BIN。`parts.txt` 给出偏移、大小、版本及散列。uImage 位于 0x3df5，内嵌 newc 从 0x1f435 开始，共 650 项。资源 ZIP 共 913 项。`layout.txt` 包含 CPIO 原始清单、解包清单、启动脚本、file、readelf -h、解释器和依赖库。
- 主程序和 BusyBox 均为 ELF32、小端 ARM EABI4。BusyBox 静态链接，应用使用 `/lib/ld-linux.so.3`。根据包内 `linuxcom.c`、`appmain: illegal option` 和启动脚本，将 0xc84c6b 的 ELF 映射到 `/mnt/linuxcom`，将 0xd0a7a3 的 ELF 映射到 `/mnt/appmain`。把解开的 `res.zip` 内容直接放进来宾内存文件系统的 `/mnt`，包括 `usbkey` 和 `mplayer`。末段与资源包的 `usr/Default.par` 长度相同但散列不同，保留资源包版本。没有模拟刷写、挂接宿主机真实介质或修改厂商程序。
- 从源码核实工具参数。首次调用由 `probe.sh` 记录，工作目录为 `~/IotAgentQemu`。QEMU 版本、工具路径、通用内核及模块散列见 `environment.txt`。所有自建 VM 使用 TCG，一次运行一台。通用内核 VM 使用 `restrict=on` 的用户态网络，仅向宿主机回环地址转发 80。

## 启动过程与阻塞点

1. **原厂内核**。`linux-2.6.30` 的加载和入口地址均为 0x70008000，内核含 `Atmel AT91SAM9G45-EKES` 标识。服务器的 QEMU 机型列表没有该开发板，选用内存覆盖该地址的 vexpress-a9 试启动。首次因音频后端报 `no default audio driver available`，见 `vendor/first/`。禁用音频输出后，约 2 秒和 6 秒两次采样均为 `R15=7000815c`，串口 0 字节，主动退出。该机型只接受 Cortex-A9，另试 ARM926 时 QEMU 直接拒绝。证据在 `vendor/{machines.txt,argv.txt,monitor.log,console.log,times.txt}` 和 `arm926/stderr.log`。CPU 和板级硬件不匹配最可疑，无法从空串口确定更具体的内核错误。
2. **通用内核**。采用 `virt,highmem=off`、Cortex-A15、512 MiB 和 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。首次把原始 CPIO 与附加归档串接，内核报 `VFS: Unable to mount root fs on unknown-block(0,0)`，后续串口写入出现 BrokenPipe，见 `original-cpio/`。改用单一 newc，规范相对路径、软链接长度、属主及目录权限，补入 console、null、诊断脚本、网卡模块和上述 /mnt 内容。保留固件原始 init、inittab、rcS 及应用文件内容。重打包后内核执行了 `/init`，未单独定位原始归档失败的唯一因素。
3. **原始用户空间**。`console.log` 第 190 行进入 init，第 240 行出现交互提示。rcS 尝试挂载 devpts 和 `/dev/mmcblk0p1`，分别报 `Invalid argument` 和 `No such device`，写入旧 hotplug 节点也失败。原无线模块 `8192cu.ko` 要求 2.6.30 ARMv5，与 6.1 ARMv7 不兼容。未出现 wlan0。初始只见 lo，随后通过串口加载 virtio_mmio、failover、net_failover、virtio_net，四项均返回 0。手动配置 eth0 为 192.168.0.1/24、lo 为 127.0.0.1。来宾状态见 `console.log` 第 264、328、346 行附近，内核输出单列于 `dmesg.log`。
4. **固件应用**。按启动脚本运行后，ps 可见 init、`sh /etc/wpa_init.sh`、`./usbkey` 等，未见持续运行的 appmain 或 linuxcom。在单独的诊断 VM 里，用原动态加载器确认依赖库均可解析，再从 /mnt 单独重跑。日志显示按键、触摸、EEPROM、RTC 及多项 `/dev/plat*` 设备访问失败，`/dev/ttyGS0` 也不存在。`diag/apps.txt` 中 `appmain exit=139`（通常对应 SIGSEGV），`linuxcom exit=255`。这是单独重跑的退出状态，未捕获首次后台进程的退出码，也未确认哪个设备导致退出。
5. **显示兼容性**。根据 `res/logo.bmp` 推定 480×272，试用 RGB565，在设备树预留 1 MiB 内存。第一版放在 /chosen 下报 `No memory resource`，见 `fb/`。改到根节点后，`fb-root/console.log` 第 154 行显示 `fb0: simplefb registered!`。在来宾里另行以 mode=0622 尝试挂载 devpts，并为 rtc0 添加 /dev/rtc 链接。RTC 访问仍报错。两个应用重跑结果仍为 139 和 255，见 `fb-root/apps.txt`。仅补显示设备不足以恢复完整业务功能。

## 复现和清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-16/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-16/out/commands.sh native'
```

第一条按顺序复现主要试验。第二条仅复现通用内核与原始启动脚本的基线。两条各自创建新的 `out/replay-*`，拒绝覆盖现有 `_work`。脚本调用同目录的 Python 和 shell 文件，需保留这些文件。每台自建 VM 的完整参数见相应 `qemu.argv` 或 `argv.txt`，串口输入、curl 命令和退出状态见 `events.log`。脚本不重演已修正的音频配置错误和早期人工 curl 的精确时点。

已单独验证 `commands.sh native`，见 `replay.log` 和 `replay-wrox8qH3/`。复跑时各段散列及 rootfs 清单一致。两份 layout.txt 仅在外层 ZIP 解出的两个文件的权限位上有差异，首轮用 unzip 预解包，复跑直接用 Python ZIP 解包。复跑端口 52619，curl 再次返回 56，来宾已关机。全套试验按上面的分步脚本执行。所有输出留在本目录，`_work/` 已删除。清理和输入校验见 `cleanup.txt`。进程清单只保留 PID 和程序名，其他任务的 QEMU 不做处理。
