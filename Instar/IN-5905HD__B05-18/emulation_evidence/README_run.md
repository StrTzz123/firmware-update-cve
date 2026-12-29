# B05-18 · INSTAR IN-5905 全系统仿真记录

**部分启动。** QEMU 的 ARM Linux 已进入用户空间，eth0 就绪，原厂 `ipc_server` 在临时环境中通过了 PTZ 初始化。媒体 SDK 初始化失败，导致原厂 Web 服务未能监听 TCP 80。原厂服务的所有 `GET /` 均为 0 字节，没有 HTTP 状态码。未上传固件，未执行升级或访问 CGI。单独的静态对照能读到升级页，只证明文件和转发链路可用。

本次通过 `ssh -o BatchMode=yes Tsinghua` 在远端 Linux 主机 `manakaao` 执行。任务目录为 `~/lab_runs/B05-18/`。9 次 QEMU 启动依次发生在 2026-12-28 16:54:13 至 17:01:46 UTC。每次均等前一台退出后再启动，时间、PID、参数和返回码见 [runs.json](runs.json) 和 [checks.txt](checks.txt)。来宾脚本会改时区，跨轮次请使用宿主 UTC 时间和内核启动后的秒数。

## 先看这些证据

| 文件 | 内容 |
| --- | --- |
| [layout.txt](layout.txt) | 两层分发包、内嵌 ZIP、展开树、大小、权限、主程序 file 和 readelf 输出、缺失路径 |
| [boot.log](boot.log) / [boot.json](boot.json) / [boot.exit](boot.exit) | 指定工具的原始输出和退出码 |
| [console.log](console.log) | 启动最完整的 compat 串口全文，含内核、驱动、网络、进程、服务报错和关机 |
| [netstat.txt](netstat.txt) / [host-ss.txt](host-ss.txt) / [probes.txt](probes.txt) | 同一轮来宾监听、宿主转发、curl 命令与输出 |
| [autoconf/console.log](autoconf/console.log) / [sensor/console.log](sensor/console.log) | 传感器配置对照及文件打开错误 |
| [static/check.txt](static/check.txt) / [static/probes.txt](static/probes.txt) | 独立静态 HTTP 对照、内容长度和逐字节校验 |
| [commands.sh](commands.sh) / [environment.txt](environment.txt) | 复跑入口和宿主工具版本 |

每个模式的目录内均有 `console.log`、`qemu.stderr`、`results.json`、`probes.txt`、`netstat.txt`。逐次快照的 `*.netstat` 取自串口，`*.host-ss` 只查当次转发端口。每条 curl 的标准输出保存在 `*.http`，标准错误保存在 `*.stderr`，均未改写。空的 `*.http` 是未收到响应的实际结果。顶层三个主日志与 compat 子目录对应文件逐字节一致。

## 样本与自动探测

- `sample.fw` 为 2,667,223 字节的 ZIP。SHA-256 为 `ec1a4c3c6cde9f1904f05fc3bcd216a4bfd99338f5f1318bce7af10bd41fb944`。内层 `update.pkg` 也是 ZIP，版本文件表明固件为 3.1.2.69，WebUI 为 1.22(758)。
- 包内只有 `mnt/mtd/` 更新树，没有可独立启动的内核、`/sbin/init`、`/bin/sh`、动态加载器、基础 libc 或整套板级驱动。按包内 `run` 的解压路径，将 `ipc_server` 和 `onvif` 两个同名 ZIP 展开到 `mnt/mtd/ipc/tmpfs/`，将 `config_default.zip` 展开到模拟根目录。含原 ZIP 共 283 个普通文件。详见 `unzip*.log`、`binwalk.log` 和 `layout.txt`。
- `ipc_server` 解压后 3,839,276 字节。ELF32 LSB ARM EABI5，CPU 属性 FA626TE / ARMv5TE，解释器 `/lib/ld-linux.so.3`，使用 armel 用户空间。ELF 与两个自带共享库的依赖见 `layout.txt` 第 646 行起。
- 已先读 `emu_boot_probe.py`。首次在 `~/IotAgentQemu` 下执行下列命令，传入未补系统组件的目录。

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-18/emu_boot_probe.py \
  --rootfs ~/lab_runs/B05-18/_work/rootfs --probe "GET /" \
  --json ~/lab_runs/B05-18/out/boot.json > ~/lab_runs/B05-18/out/boot.log 2>&1
```

工具返回 1，`arch=unknown`、`web_daemon=""`、`outcome=UnsupportedArch`。该分支在创建 VM、分配 host_port 和发 HTTP 前就返回了，也未写入 --json 文件。已验证 stdout 是有效 JSON 并原样复制为 `boot.json`。工具的 `_detect_rootfs_arch` 检查常见 bin、sbin、lib 目录，未覆盖该更新树的 `/mnt/mtd/ipc`。架构依据来自实际 ELF。

## 补建的启动环境

使用远端 `qemu-system-arm` 10.2.1、TCG、virt、Cortex-A15、单核、256 MiB、`~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 和同目录配套的 failover、net_failover、virtio_mmio、virtio_net 模块。自建 gzip/newc initramfs，`rdinit=/init`，串口 ttyAMA0。来宾文件系统只驻留在内存中。没有使用宿主磁盘或共享目录。网络为 QEMU user 模式，`restrict=on`，每轮只转发一个 TCP 端口到远端宿主 127.0.0.1。

基础运行库和 BusyBox 来自 Debian armel 的二进制包，使用 curl 经 HTTPS 下载至 `_work/deb`，dpkg-deb 仅解压。包括 BusyBox 1.35、glibc 2.36、libgcc、旧版 libssl1.0.0 和诊断用 strace 6.1。URL、版本和下载文件摘要在 `packages.urls`、`deps.log`、`packages.sha256`，复跑时校验摘要。未向宿主安装软件。原厂 `libiconv_plug.so` 缺失，先用加载器记录原文，再在来宾内令该库名指向提供 iconv 系列函数的 libc。只证实可以完成动态装载，字符集行为未验证。复制样本的 `libNetLib.so`、`libiniparser.so` 和 `firmware.ini.new` 到对应运行位置。未修改原厂 ELF。初始包和复跑目录都只在任务目录中解压。

## 各轮启动结果

| 目录 | 宿主回环端口 | 来宾 TCP 目标 | 现象 |
| --- | ---: | ---: | --- |
| direct | 33541 | 80 | 直接启动原厂 ipc_server，报 `workthread: ptz init failed!`。curl 56。首轮 netstat 不支持 -p，保留原错，后面改用 -lntu。 |
| vendor | 39649 | 80 | 执行未改写的包内 run。恢复脚本引号解析失败，udhcpc 不接受 -h，eth0 留在 170.254.48.101。run 算术语法错误退出 2。两次快照无监听，转发目标地址与来宾实际地址不符，curl 两次超时 28。 |
| compat | 44729 | 80 | 兼容启动脚本拉起 mdns、ipc_server、sd_detect 及后续 onvif。PTZ 通过后媒体 SDK 失败。curl 两次均为 56。 |
| media | 53153 | 80 | 单独运行 ipc_server 观察设备打开操作，PTZ 串口可打开，reset、light 缺失。 |
| static | 59977 | 8081 | 单独的 BusyBox httpd 静态对照。三个 GET 均返回 HTTP 200。 |
| paths | 59237 | 80 | 记录启动前段的文件访问；前 260 行主要为加载器及配置读取。 |
| sdk | 57719 | 80 | 单独启动时未生成 sensor.conf，文件打开返回 ENOENT。 |
| sensor | 44787 | 80 | 使用 load_media 脚本列出的测试值 sensor=1，读配置后打开 /dev/i2c-0 失败。 |
| autoconf | 49441 | 80 | 使用未改写的 chksensor 输出 sensor=7。打开 /dev/encript 失败，媒体和 Web 仍未启动。 |

表内宿主端口仅在对应 VM 运行期间有效。所有固件轮次均使用目标 `192.168.0.158:80`。media、paths、sdk、sensor、autoconf 的 GET 均为 curl 56。退出码 0 表示 QEMU 正常关机，不能据此判断固件应用可用。

## 启动最完整的一轮

1. 在来宾临时文件系统内将 `conf.new/*.ini` 覆盖到默认配置，移开 `afterUpdate` 标记，跳过不兼容的恢复分支。关闭 DHCP，使用包内静态地址 192.168.0.158/24，临时生成只含网卡 MAC 的 config_priv.ini。副本 `/lab/run-ash` 移除了两处算术表达式共四个多余反斜杠。原始 `run` 保留。
2. 挂载 devpts，把来宾 `/dev/rs485` 及 `/dev/ttyS0` 到 `ttyS3` 映射到 PTY 分配器。程序报告 `workthread: ptz init succeed.`，不代表真实电机可用。主串口第 191 行进入自建 init，第 251、311–312 行可见 encript.ko、dvr_common.ko、dvr_enc.ko 缺失。load_media 访问板级寄存器时还有 external abort。来宾随后继续运行。run-ash 最终退出 1，已派生的原厂进程仍在。
3. 主串口第 399–405 行出现下列报错链。共记录到 28 次 Web 初始化因媒体失败。单独运行 chksensor 返回 0 并产生 `sensor=7`，这只是仿真环境下的程序输出。按该值运行时，`autoconf/console.log` 第 341–343 行显示成功读取 sensor.conf，随后打开 `/dev/encript` 返回 ENOENT。另一个测试值下 `sensor/console.log` 第 305 行出现 `/dev/i2c-0` 缺失。两轮均无法完成 SDK 初始化。缺失的设备、驱动和平台配置是主要障碍，无法据此确定补一个节点就能恢复。没有对设备交互结果或原厂 Web 响应做伪造。

```text
HI_Media_SDKInit: HI_SDK_Init() error!
HI_Media_Init: init sdk failed!
HI_Websvr_Init: init media failed!
workthread: websvr start failed!
```

4. 启动后约 17.75 秒和 42.72 秒，来宾 `netstat -lntu` 均显示 UDP 5353 和 UDP 33179，地址均为 0.0.0.0。对照 `/proc/net/udp` 的 inode 10329、10325 及 `/proc/430/fd`，两个套接字均归属原厂 mdns。后者为此次运行的临时端口。mdns 的参数含 `_http._tcp -p 80`，仅表明它尝试发布服务。没有观察到 TCP 监听。onvif 进程启动后报 `login dev failed!` 和 `start stream failed`。配置中的 HTTP 80、RTSP 554、RTMP 1935、ONVIF 8080 均未在两次监听快照出现。
5. 远端宿主 ss 证实 `127.0.0.1:44729` 由 QEMU 持有。两次 `GET /` 原文均为 `curl: (56) Recv failure: Connection reset by peer`。无 HTTP 响应头和正文。没有可确认在线的原厂 Web 或升级接口。

## 静态页面对照与适用范围

单独启动的来宾只运行 BusyBox httpd，文档根为更新包自带的 `/mnt/mtd/ipc/web`。同一网络模式下，访问 `127.0.0.1:59977` 转发至来宾 8081。`/` 对应空的 index.html，正文 0 字节。`/firstpage.html` 为 1,997 字节，`/update.html` 为 2,969 字节。三者均与原始文件逐字节一致。可用于确认静态文件和 HTTP 转发。未验证浏览器渲染、原厂动态页面、认证或升级流程。若要继续验证原厂服务，关键材料是该型号匹配的完整基础系统、设备配置、可工作的板级外设和驱动。

## 复跑与清理

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-18/out/commands.sh compat static'
```

不带参数会按表中顺序逐次启动。只传 `layout` 会在解包和自动探测后退出。复跑输出写入独立的 `out/replay-*/out/`，退出时自动删除该次工作目录。本次已用 `autoconf` 实测复跑入口，结果归档在同名目录。早期版本的 guest-init.sh 和构建记录保留在相关轮次目录中。复跑使用汇总后的脚本，端口、PID 和时间会变化。完整命令以各轮 results.json 和 probes.txt 为准。

[cleanup.txt](cleanup.txt) 记录 SHA-256 校验、工作目录移除和 QEMU 核查。共享服务器上可能另有与本任务无关的 VM，只核对本任务的名字与 PID，不结束其他进程。
