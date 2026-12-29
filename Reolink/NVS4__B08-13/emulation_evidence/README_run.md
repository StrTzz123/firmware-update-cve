# B08-13 · Reolink NVS4 固件 QEMU 启动记录

**结论：原厂内核启动未确认。替换内核后，原厂用户态启动到了应用层，手动配置原厂 nginx 后 HTTP 和 HTTPS 首页均可访问。** 本次验证涵盖首页传输，未登录、调用业务 API、提交升级请求或写入闪存。不能据此判定录像、升级或 Web 交互全流程可用。

执行时段为 2026-12-29 02:54:19 至 03:05:59（服务器时间 UTC+08）。样本 `sample.fw` 的 SHA-256 为 `b270dda696110a6503c4b6e67a0c031fb62d159746682240d567ebfadad1a46c`，运行前后相同。所有端口均为当时的记录，虚拟机已关机。

## 最终一轮的结果

| 来宾服务 | 当时的服务器回环端口 | 手动启动 nginx 前 | 启动后两次 GET / |
|---|---|---|---|
| HTTP 80 | 127.0.0.1:42583 | curl 56，连接重置 | 两次 200 OK，正文各 41,845 字节 |
| HTTPS 443 | 127.0.0.1:57953 | curl 35，连接重置 | 两次 200 OK，正文各 41,845 字节 |

- `compat/times.log` 记录了 QEMU 启动后约 57、71 和 92 秒的请求。curl 使用 Host 192.168.76.10，HTTPS 使用 -k，仅验证能否取回页面，未验证证书信任链。
- 四份 200 响应的 Content-Type 均为 text/html，正文均与固件自带的 `/mnt/app/www/index.html.org` 逐字节一致。SHA-256 为 `e261c536de9c74a348c67e230bf789fa4e91a9144d85955fde576095cd3aa6d2`，见 `verify-http.txt`。来宾中 `www/index.html` 链接到固件生成的 `/mnt/tmp/index.html`，cmp 也返回 0。
- `boot.json` 和 `boot.log` 保留指定工具的初次失败。顶层 `result.json`、`console.log`、`guest.log`、`netstat.txt`、`host-ss.txt`、`probes.txt` 是最终 `compat/` 目录的副本。优先查看 `key-lines.txt` 的行号索引。每次 curl 的 stdout（含响应头）原样保存在对应目录的 `*.raw`，stderr 保存在 `*.stderr`。连接失败时 stdout 可以为空。

## 固件与解包

- 在 Tsinghua（主机名 `manakaao`）的 `~/lab_runs/B08-13/` 执行。服务器时间采用 UTC+08，来宾内核和 HTTP Date 采用 UTC。版本、工具及内核校验值见 `environment.txt`。
- ZIP 内为 `NVS4.473_26021144.paks` 和 NVR 升级指南。包头、应用卷 version.json 都指向 `NVR_NNT3NA54P` 和 `v3.6.4.473_26021144`。按 SKAP 总长度及连续的七个 SGMI 记录切分，验证每段边界与长度。段名、偏移、容量、哈希、解包后的目录和链接、ELF 头及动态依赖见 `layout.txt`。
- `fs` 位于 `0x004ab630`，是 UBI 上的 UBIFS。以普通用户解出，再按 inode 模式恢复执行位，模式掩码为 0755。`app` 位于 `0x00e4b688`。对它直接使用 ubireader_extract_files 报 `UBIFS Fatal: Super block error: Wrong node type.`，原文在 `extract-app.log`。导出 UBI 逻辑卷后，file 识别为 SquashFS 4.0/XZ。unsquashfs 将它解到 rootfs 的 `/mnt/app`，与 S00_PreReady 中的挂载点一致。
- 设备树含 `novatek,na51103` 和 `arm,cortex-a53`。BusyBox、nginx、cgiserver.cgi、upgrade 等是小端 ARM ELF32、EABI5、硬浮点，解释器为 `/lib/ld-linux-armhf.so.3`。readelf -A 显示 ARMv8-A 属性。文件以 root 属主写入来宾 cpio，未在宿主执行固件程序。

## 逐轮记录

| 阶段 | 观察与证据 |
|---|---|
| 指定工具 | 在 `~/IotAgentQemu` 调用原版 emu_boot_probe.py。识别 armhf、glibc，选中指向 BusyBox 的 `/usr/sbin/httpd`。53.785 秒，脚本退出码 0，JSON 为 `BootFail`、`no TCP listener on guest port 80`。127.0.0.1 的 45007/34489/42955 分别转发 80/443/8080。GET / 报 `ConnectionResetError: [Errno 104] Connection reset by peer`。见 `boot.json`、`boot.log`、`harness-curl.txt`、`harness-live.txt`。|
| 原厂 4.19.148 | 去掉 uImage 头，使用原 zImage、合并的 initramfs 和 virt 自动设备树。cortex-a15 与 max 在 15、18 秒内均无串口字节，timeout 状态 124。见 `stock*`。未能证明原厂内核完成启动，空串口也无法定位停在哪条指令。QEMU 机型列表未见对应板型，virt 外设及串口与原板的差异可能影响启动。|
| 替换内核，cortex-a15 | `baseline/` 到达原厂 S99_Sysctl，随后有 `Illegal instruction`，GET / 重置。早期诊断缺少 /dev/null，未取得完整 netstat，按该实例 PID 与命令行核验后停止。|
| Cortex-A53 选项 | 原厂内核与替换内核都试过 `qemu-system-aarch64 -cpu cortex-a53,aarch64=off`。本机 TCG 不支持该选项，启动前即退出，原文见 `stock-a53-qemu.log`、`a53/qemu.log`。|
| 替换内核，max | `armv8/` 补建 /dev/null，改用 qemu-system-arm 的 max CPU。应用进程与本地 IPC 启动，80/443 未监听。此轮诊断走串口，进程输出相互穿插。后两轮等待 virtio 端口就绪，诊断单独写入 guest.log。|
| 原厂生成配置 | `web/` 的 normal 阶段 80、443 均无监听。随后手动执行原厂 nginx 的 `-t` 及启动命令，直接使用来宾自动生成的 `/mnt/tmp/nginx.conf`。语法检查通过。127.0.0.1:38041 转发到 80，两次 GET / 返回 `HTTP/1.1 500 Internal Server Error`，53723 转发到 443 仍连接重置。见 `web/guest.log` 与 `web/*.raw`。|
| 模板兼容配置 | `compat/` 再次冷启动。固件生成的配置仍含 `$http_flag = "1001"` 时 `return 500` 的分支（guest.log 第 261–264 行），与上一轮现象吻合。另用固件自带模板显式开启 HTTP/HTTPS，原厂 nginx 成功返回首页。|

## 启动方式与限制

QEMU 10.2.1 使用 `virt,highmem=off`、`-cpu max`、2 vCPU、768 MiB 和 TCG。内核为服务器已有的 Debian `6.1.0-50-armmp`。启动参数和实际端口见 `compat/qemu-command.txt`。来宾 `uname` 报 armv7l。initramfs 包含原厂根文件系统、预置的应用目录，以及单独追加的实验脚本和匹配内核的 virtio 模块。没有改写原厂 ELF 或启动脚本。

1. `guest-start.sh` 在来宾加载 virtio 模块并设置 eth0 为 192.168.76.10/24，lo 为 127.0.0.1。独立的诊断进程通过 virtio 串口记录进程、监听、挂载和配置摘要。随后执行原厂 `/init`，BusyBox init 作为 PID 1，依次执行 rcS、S00_PreReady、S05、S10_Net、S15_hdal_init 和 S99_Sysctl。自建联网实例使用 QEMU user 网络、restrict=on，宿主转发仅绑定 127.0.0.1。
2. 初始挂载报告 `ubiattach: can't open '/dev/ubi_ctrl': No such file or directory`，`/dev/ubiblock1_0` 和 `/dev/mtdblock8` 都无法挂载。应用仍可从 initramfs 的 /mnt/app 读取。/mnt/para 由内存目录承载，来宾自动生成部分配置，关机即丢失。
3. 串口记录了 40 条 `invalid module format`。原厂 4.19.148 模块与 6.1.0-50-armmp 的版本标记不符。还出现无效 GPIO、VLAN 创建失败、缺少 /proc/linkstat/value，以及看门狗不可用。QEMU virt 未复现原板 NAND、交换芯片和视频硬件，末次 ps 未见 recorder、play。原厂内核与硬件支持仍是完整启动的主要缺口。
4. `guest-observe.sh` 先记录两次快照，确认 Web 端口未监听后，读取 `/mnt/app/nginx_conf/conf/nginx.conf`，只向来宾 `/mnt/tmp/lab.conf` 写入模板渲染结果，保留原来生成的 nginx.conf。HTTP 和 HTTPS 开关均为 1，端口 80、443。RTMP 限于 127.0.0.1:1935，第一次测试 `rtmp_switch 0` 被拒，改为 `off` 后通过。使用原厂 `./nginx -p /mnt/tmp/ -c /mnt/tmp/lab.conf` 启动。日志见 guest.log 第 271–284 行，兼容配置由实验脚本提供，固件默认状态下未观察到 Web 监听。

## 末次监听和进程

| 来宾绑定地址 | 端口 | 进程与观察 |
|---|---|---|
| 0.0.0.0 TCP | 80、443 | nginx，主进程 PID 666，netstat 按配置名显示为 lab.conf |
| 0.0.0.0 TCP | 6666、9000 | 分别为 netclient、netserver，启动 nginx 前已出现 |
| 127.0.0.1 TCP | 9527、1935 | cgiserver.cgi 的 FastCGI、nginx 的 RTMP 监听。RTMP 开关为 off，仅记录套接字 |
| 0.0.0.0 UDP | 2000、2009、54627 | 分别为 netserver、factory、netclient。最后一个端口在各轮之间有变化 |
| 127.0.0.1 UDP | 9550、9556、9600、9601 | 依次属于 onvif、rtsp、netclient、netclient |

仅向本机转发的 HTTP/HTTPS 发送 GET /。netstat 中的其他套接字未做协议验证。模板中 CGI 的 FastCGI 上游为 127.0.0.1:9527。S99_Sysctl 通过 spawn-fcgi 拉起 cgiserver.cgi，末次 ps 仍有 `./upgrade`（PID 225）、router、device、netserver 等，串口有 UPDM 的 IPC 记录。尚无升级成功的证据。

## 复现与清理

从客户端运行以下命令。默认重跑指定工具和最终兼容配置。设置 FULL=1 可连同失败对照一起重跑。脚本需要同一服务器上现有的工具环境和内核，按样本哈希检查输入，在全新 `out/replay-*` 中写入结果，不覆盖本次记录。端口按轮动态分配。实际运行逐步执行，整理后的脚本通过语法检查，未整份重放。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-13/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'FULL=1 bash ~/lab_runs/B08-13/out/commands.sh'
```

`commands.sh` 保存解包、初次探测、构建和分轮调用命令，配套的 `run_vm*.py` 和 `guest-*.sh` 也需保留。各轮的 QEMU 命令和时间线在对应目录。初次探测工具的临时目录由其自行回收。原始串口含大量连续点号和终端控制字符，已按原样保留。

本任务各轮串行运行。最终串口第 690 行为 `reboot: Power down`，QEMU 退出码 0。已删除 _work/，`pgrep -a qemu-system` 按本任务目录核验为零，其他任务的实例未操作。服务器末次转发端口已无监听。见 `cleanup.txt`。
