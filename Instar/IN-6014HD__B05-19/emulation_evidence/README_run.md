# B05-19　INSTAR IN-6014 固件 QEMU 启动记录

**部分启动。** 清华服务器上的 QEMU 已引导 Linux，能运行原厂启动脚本、`ipc_server`、`mdns` 和 `onvif`。在提供伪串口后，主程序完成云台初始化，随后媒体 SDK 初始化失败，Web 服务随之停止。五轮共 15 次 `GET /` 都没有 HTTP 状态行或响应字节。没有执行升级、上传或写入设备闪存。当前环境无法验证原厂 Web 界面或升级流程。

## 样本和解包

- 远程入口为 `ssh -o BatchMode=yes Tsinghua`，工作目录为 `~/lab_runs/B05-19/`。宿主机时间以各轮 `events.log` 的 UTC 为准。串口包含应用按自身时区打印的时间。
- `sample.fw` 共 2,667,317 字节，SHA-256 为 `609683b7a09dddad5af09454b8dc9149522c84755bc78c2860d8b540e629d5c4`。内容是外层 ZIP 和内层 ZIP 格式的 `update.pkg`。版本文件显示固件 3.1.2.69、WebUI 1.22(758)。
- 内层有 258 个条目，含 242 个普通文件，全部在 `mnt/` 下。应用位于 `/mnt/mtd/ipc`。其中 `web/` 有 153 个文件，`index.html` 为 0 字节，`update.html` 为 2969 字节。静态文件存在无法证明服务可用。包内没有基础 rootfs、内核、系统 init 或动态加载器，`ipc/modules/` 是空目录。
- `ipc_server` 和 `onvif` 文件本身仍是 ZIP。按 `run` 的逻辑展开到 `ipc/tmpfs/`。主程序 3,839,276 字节，ELF32 小端 ARM EABI5，FA626TE / ARMv5TE，解释器 `/lib/ld-linux.so.3`，动态链接。主程序 SHA-256 为 `63c916a94386375859235ba4d6604daeb38b6bfce99e4c165190b3f004251e57`。详见 `layout.txt` 第 1733 行起，以及 `unpack.log` 和 `guest-info.txt`。

## 首次运行指定工具

先读 `emu_boot_probe.py`，再在 `~/IotAgentQemu` 下执行以下命令。禁用 Python 字节码写入，临时目录和缓存均设在本次工作目录下。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
B=$HOME/lab_runs/B05-19
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$B/_work/tmp XDG_CACHE_HOME=$B/_work/cache
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python "$B/emu_boot_probe.py" --rootfs "$B/_work/rootfs" --probe "GET /" --json "$B/out/boot.json" > "$B/out/boot.log" 2>&1
```

工具返回码为 1，`outcome=UnsupportedArch`，`arch=unknown`，`web_daemon=""`，未创建 VM，也没有 `host_port` 或 HTTP 结果。该工具的架构判定只检查常规 bin、sbin、lib 等位置，未覆盖此包的应用目录。此分支打印 JSON 后直接返回，代码未写 `--json` 文件。已将校验有效的 `boot.log` 逐字节复制为 `boot.json`，退出码见 `boot.rc`。手工启动记录另存。

## 全系统仿真

采用 `qemu-system-arm` 10.2.1、TCG、virt、Cortex-A15 单核、256 MiB、`~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 及其 virtio 模块。通过 cpio + gzip 生成临时 initramfs，用 BusyBox `/init` 挂载 proc、sysfs、devtmpfs，配置网络再启动厂商应用。此内核和 initramfs 由实验环境提供，未复现原板引导及硬件。

从 Debian 官方仓库及归档下载 armel 版 BusyBox、glibc、libgcc、libssl 1.0.0 和诊断用 strace，仅解包到 `_work/`。来源及哈希见 `package-urls.txt`、`packages.sha256`、`gettrace.log`。使用包内 `libiniparser.so`、`libNetLib.so`、`config_default.zip` 和 `firmware.ini.new`。缺失的 `libiconv_plug.so` 在来宾内链接到 glibc，以解析程序所需的三个 iconv 符号。加载器检查及启动输出见串口。未修改原厂 ELF。来宾的网络限制为 `restrict=on,ipv6=off`，宿主机仅绑定回环地址，未对外开放端口。

每轮独立启动和关机，按下表顺序执行。各轮均保存完整串口、实际 QEMU 命令、宿主机时间线和 curl 原始输出。

| 目录 | QEMU PID | 本轮配置与主要观察 |
| --- | ---: | --- |
| `vendor/` | 2862351 | 直接执行原厂 `run`。配置迁移报引号错误，udhcpc 不接受 `-h`，eth0 停在 170.254.48.101。脚本报 `arithmetic syntax error` 返回 2。BusyBox 不支持 netstat 的 `-p`，保留错误及 /proc/net 的空表。curl 三次超时，退出码 28。 |
| `compat/` | 3527057 | 仅在副本中去掉两处算术表达式的四个多余转义符，关闭配置中的 DHCP，使用原有静态 IP。改用 `netstat -lntu` 和 /proc 关联进程。主程序反复出现 `ptz type: rs485` 和 `workthread: ptz init failed!`。 |
| `pty/` | 151214 | 首次加入 PTY。内核已经创建 ttyS0，日志为 `/dev/ttyS0: File exists`，云台仍未初始化。 |
| `pty2/` | 705689 | 在来宾 devtmpfs 移开已有 ttyS0–3，将这些端口和 rs485 指向各自独立的伪终端。只提供终端接口，未模拟云台响应。云台初始化成功，接下来 35 次记录 Web 启动失败。 |
| `trace/` | 1466867 | 保留上述环境，用来宾 strace 记录主程序设备访问以及 bind/listen 调用。复现媒体 SDK 错误和 14 次 Web 启动失败。来宾正常断电。 |

脚本 `runRestoreConfig.sh` 的 `syntax error: unterminated quoted string` 在后续轮次仍存在。启动还提示 `config_priv.ini`、`config_devtype.ini` 和 `config_platform.ini` 等出厂配置缺失。这些错误与使 Web 停止的直接日志分开记录。脚本的退出状态、主程序是否就绪、QEMU 进程退出码是三项不同的结果。

## 关键证据和限制

`console.log` 是最后一轮的原始串口。第 264、342–343 行记录找不到 `encript.ko`、`dvr_common.ko`、`dvr_enc.ko`，还出现 I²C、复位、灯光设备错误。第 516–528 行的原文节选如下。

```text
workthread: ptz init succeed.
open light komod failed!
open failed 
HI_Media_SDKInit: HI_SDK_Init() error!
HI_Media_Init: init sdk failed!
HI_Websvr_Init: init media failed!
workthread: websvr start failed!
ipc_server stop: 2026-12-28 18:05:54
```

第 1409 行起为设备调用节选。伪终端可以打开，但不支持全部专有 ioctl。第 1420 行起多个工作进程反复出现下列错误。

```text
617   openat(AT_FDCWD</mnt/mtd/ipc>, "/dev/encript", O_RDWR|O_DSYNC) = -1 ENOENT (No such file or directory)
```

记录支持的结论是媒体 SDK 依赖的板级运行环境不全，随后 Web 初始化失败。现有证据不足以将全部故障归结到单个设备。若要复现真实升级流程，仍需该型号匹配的基础系统、设备配置、板级驱动及相应硬件支持。没有替换 Web 服务器或伪造 HTTP 响应。

## 接口、端口和请求

- 最后一轮的 `eth0` 是 `192.168.0.158/24`，`lo` 是 `127.0.0.1`。QEMU 端口转发为 `127.0.0.1:18519 → 192.168.0.158:80/tcp`。宿主机 `ss` 确认监听进程属于本轮 QEMU。采集的来宾套接字表没有 TCP 监听。
- `mdns` 进程注册参数含 `_http._tcp -p 80`。最终快照为 UDP `0.0.0.0:5353` 及 `0.0.0.0:51324`。后者是随轮次变化的端口。第 828–831 行的 PID 586 文件描述符与第 1697–1698 行 UDP inode 10651、10647 相互对应，两者均属 mdns。服务声明不能证明 TCP 80 已就绪。
- `onvif` 进程出现，反复报 `onvif: login dev failed! handle=0` 和 `onvif: start stream failed(ret=0x41001)! handle(alarm)=0`，未确认可用的 ONVIF 服务。配置中的 HTTP 80、RTSP 554、RTMP 1935、RTP 6600 均未在来宾监听快照中出现。
- 各轮分别在 early、middle、late 阶段从宿主机执行一次 `curl`，请求 `GET /`，Host 为来宾地址。前三次超时，其余 12 次均为 `curl: (56) Recv failure: Connection reset by peer`。所有响应文件都是 0 字节，未确认任何可用 HTTP 接口。每轮另有一次 final 套接字快照。

## 文件和复现

- 顶层 `console.log`、`netstat.txt`、`host-ss.txt`、`probes.txt`、`qemu.cmd` 为最后一轮的逐字节副本。`device-trace.txt` 是串口中设备调用区段，保留了前 85 条筛选记录及并发输出。串口中偶有异步消息穿插。
- 分轮目录内的 `*.http` 是 curl 的原始标准输出，`*.curl.log` 为详细标准错误，`probes.txt` 汇总命令、输出和返回码。另存 `qemu.log`、`events.log`、`http.json`、`host-ss-after.txt`。跨轮摘要见 `runs.json`。所有时长与进程号均按实测记录。
- 在工作站运行下列命令即可在服务器上复现。脚本写到新的 `out/replay.XXXXXXXX/out/`，保留本次结果。依赖前述内核、服务器工具链和 Debian 包下载地址。脚本会依次重建和启动五轮，退出时移除本次重放的临时目录。为避免使用已经删除的 initramfs，请用整套脚本复现。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-19/out/commands.sh'
```

`preflight.log` 记录了使用已下载软件包重新解包、运行指定工具、构建五个镜像及比较最后一轮来宾文件的结果。预检未额外启动 VM。`verification.txt` 和 `runs.json` 核对串行顺序、关机状态、快照及请求数量。清理与样本校验见 `cleanup.txt` 和 `integrity.txt`。远端是共享服务器，`qemu-before.txt` 和 `qemu-after.txt` 只保留 pgrep 所列进程的 PID、程序名和任务归属，未动其他任务。

