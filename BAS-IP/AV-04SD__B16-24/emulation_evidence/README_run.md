# B16-24 固件仿真记录

2026-12-28，Tsinghua，服务器时间 UTC+08。工作目录 `~/lab_runs/B16-24`。全部解包、构建、QEMU 和 curl 操作均经 `ssh -o BatchMode=yes Tsinghua` 在服务器进行。

## 结论

**ARM 全系统虚拟机已启动，原样本主 Web 界面可访问。** Linux、网卡、内存数据分区、`prepare-fs`、`monitor`、`desktop -b`、`dnake_nvs` 均进入运行状态。主界面由样本的 `desktop` 提供。启动备用服务器前后，两次请求 80 端口的首页都返回 HTTP 200，正文与解包的 `http/index.html` 逐字节相同。首页标题是 Panel web interface。检查覆盖了 HTTP 交付和静态文件内容，未执行浏览器交互、登录、上传、刷写、断电恢复或升级兼容性测试。

样本只包含设备的应用分区。这里使用通用 ARM Linux 和补充的 Android 用户态组件，未复原厂商引导链、完整 Android 系统、物理闪存、设备驱动和音视频硬件。末轮已正常关机，以下端口是运行时记录，当前不提供在线服务。

## 样本和启动入口

- `sample.fw` 共 24,891,596 字节，SHA-256 为 `e5861be31524656b3a4c9183466fe9301b22a9624de9091fc08bf0c0fbc2cb09`。开始和结束校验一致。
- `bin/version.json` 标识 AV-04SD，Panel，3.14.2，日期 26.10.2026。偏移 0 为小端 CramFS v2，长度 24,891,392 字节。7z 报告 `There are data after the end of archive`，尾部 204 字节未作为文件系统内容使用，未截断样本。解出 49 个目录、813 个文件条目。7z 在此环境未保留执行位且把符号链接写成了文本，用 `7z l -slt` 的模式恢复了权限及 3 个链接。目录、ELF 和依赖见 `layout.txt`、`7z-list.txt`。
- 主程序为 ELF32 LSB ARM EABI5，`desktop` 目标 Android API 19，解释器为 `/system/bin/linker`。`bin/init.rc` 的解释器为 `/system/bin/sh`，引用 `/dnake` 和 `/dev/block/nandf`。样本没有完整的 `/system`、常规根文件系统初始化程序或可直接引导的原厂内核。脚本原文见 `init.rc.orig`。
- 先在 `~/IotAgentQemu` 运行指定的 `emu_boot_probe.py --rootfs .../_work/rootfs --probe "GET /" --json .../out/boot.json`。返回码 1，`arch=armel`、`libc=["unknown"]`、`outcome=NoWebDaemon`，尚未启动 VM、分配 host_port 或发送请求。自动发现的 mini_httpd 候选包括 `sbin/` 和 `usr/sbin/`，样本实际放在 `bin/`，且 init.rc 中启动 mini_httpd 的行已注释。工具早退时只打印 JSON，`boot.log` 保留原始输出，`boot.json` 是从它解析后格式化保存的等价内容。自建 VM 的实际结果在 `vm.json`。

## 末轮服务与 HTTP 证据

QEMU PID 3152471，21:51:26 至 21:52:22，运行 56.55 秒，退出码 0。主机端口均只绑定服务器回环，使用 `curl -q --noproxy '*' --http1.1 -i --raw`，Host 与指定探测工具一致为 `192.168.0.1`，未附带凭据。进程归属以 /proc/net socket inode 和 /proc/PID/fd 对照。各次取样的原文及解析结果见 `netstat.txt`、`sockets.txt`、`ports.tsv`。

| 客体端口 | 进程 | 服务器 127.0.0.1 端口 | 观测结果 |
|---|---|---|---|
| TCP 80 | desktop，PID 185 | 35163 | `GET /` 两次均为 200，`GET /manifest.json`、`GET /static/device.js` 均为 200 |
| TCP 81 | dnake_nvs，PID 201 | 48019 | `GET /` 返回 405，响应头含 `Server: gSOAP/2.8` 和 `application/soap+xml`。未测试 SOAP 调用 |
| TCP 8554 | dnake_nvs，PID 201 | 未转发 | 监听，启动日志报告 `rtsp://0.0.0.0:8554/ch01`，未验证媒体流 |
| TCP 8080 | mini_httpd，PID 434 | 56701 | 手动启动样本中的备用服务，`GET /` 返回 401 和 Basic 认证提示，未尝试登录 |
| TCP 443 | 未观察到监听 | 33717 | QEMU 预留转发，未发 HTTPS 请求 |
| UDP 8300、8420 和本机 9801 | desktop | 未转发 | 前两项绑定 0.0.0.0，9801 绑定客体 127.0.0.1 |
| UDP 3702 和本机 9870 | dnake_nvs | 未转发 | 3702 绑定 0.0.0.0，9870 绑定客体 127.0.0.1 |

另有随采样变化的临时 UDP 套接字。宿主 `ss` 的 QEMU 转发监听见 `host-ss.txt`，仅凭转发不能判断客体服务已就绪。HTTP 响应含头部及正文，逐个保留于 `*.http`，对应错误输出在 `*.stderr`，命令和合并记录在 `probes.txt`。首页 1551 字节、manifest 421 字节，与样本完全相同。device.js 的 30 字节正文将单引号换成了双引号，型号仍为 `av04sd`。逐项 SHA-256 及差异在 `body-checks.txt`。

## 自建虚拟机的做法

1. 使用服务器 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` 及配套的 virtio_mmio、failover、net_failover、virtio_net、virtio-rng 模块。QEMU 10.2.1，virt，Cortex-A15，TCG，2 vCPU，768 MiB，串口 ttyAMA0。实际参数见 `qemu-command.txt`。没有宿主共享盘或物理块设备，使用 `restrict=on` 的用户态网络，未使用桥接。
2. 用 `build_initramfs.py` 生成 newc + gzip 内存根文件系统，BusyBox 为 Debian armhf 静态版。将解包内容放在客体 `/dnake` 下。排除 .ssh、证书目录、dropbear 和 scp，未启动远程登录。原始 ELF 未打补丁。先尝试原脚本与 mini_httpd，记录解释器缺失的退出码 127。再从 Android API 19 ARM v7a r05 模拟器镜像选取 linker、Bionic 和依赖库、logwrapper 及 tzdata，创建空的 Android 属性区。仅补充运行所需组件，未运行完整 Android 框架。
3. `guest-init.sh` 在客体中根据原始 init.rc 生成 `/tmp/app.rc`。使用 96 MiB tmpfs 替代 `/dnake/data` 的 NAND 挂载，跳过原脚本内的 adbd、insmod、dropbear 和复制升级工具的步骤。保留 prepare-fs 和 monitor，给 prepare-fs 前台调用设置 5 秒限时。monitor 自行尝试加载的厂商模块仍会失败。`/var/bin/upgrade: not found` 源于本次主动省略该复制步骤，样本中原有 `bin/upgrade`。未执行固件更新。
4. 等待 monitor 启动应用。约 19 秒时先观察到 8554，约 42 秒时已监听 80、81、8554。固件把 eth0 地址改为 `192.168.1.90/24`，默认网关改为 `192.168.1.1`。保留该设置，给同一客体网卡补上 `10.0.2.15/24`，恢复 QEMU 本机转发。首次 GET 在启动备用服务之前完成。随后按原脚本注释中的参数运行 mini_httpd，端口单独设为 8080，再次核对主站。
5. 约 52.8 秒客体内核打印 `reboot: Power down`。每轮仅启动本任务的一台 VM，退出后才开始下一轮。原始串口、进程、网卡和启动错误均在 `console.log`，QEMU 标准错误单独记录于 `qemu.stderr`。原始日志可能包含设备自动生成的运行配置，仅供本地查看。

## 失败记录与局限

| 轮次 | 证据与调整 |
|---|---|
| attempt-01，PID 1415198，21:48:22–21:48:58 | 仅补 Android 运行库后，prepare-fs 和 mini_httpd 报 `Segmentation fault`，mini_httpd 退出码 139。curl 报 `(56) Recv failure: Connection reset by peer`。BusyBox 不支持 ps -w 及 netstat -p，第二轮改用 ps -o、netstat -lntu 及 socket inode 对照。 |
| attempt-02，PID 2332772，21:49:59–21:50:42 | 启动跟踪显示 `/dev/__properties__` 返回 ENOENT 后收到 SIGSEGV。补空属性区前后，同一 mini_httpd -V 从 139 变为 0，显示 1.19。此时 monitor 和 dnake_nvs 能运行。过早在 80 启动备用服务，desktop 报 `Unable to connect daemon to port: 80`。两次 curl 报 `(28) Operation timed out after 6002 milliseconds with 0 bytes received`。末轮延长等待、记录并补回转发 IP、分离端口。 |
| 末轮，out/ 根目录 | 主站工作。样本驱动的 vermagic 为 3.4.39，客体 Linux 6.1 下出现 `invalid module format`。缺少 GPIO、显示、摄像头、音频等实际硬件。dnake_media 的 libaw_api.so 依赖无法满足，原文含 `library "libcedarxplayer.so" not found`。dnake_talk 未在最终进程表中驻留。仍见 `setprop: not found` 等 Android 服务缺失告警及 MQTT 连接失败。 |

两次诊断轮的原始命令、串口、进程、探测结果和脚本各保存在对应子目录中。首轮下载因单连接速度慢而中止，`download.log` 是未完成文件的报错。后续通过分段下载重新组装完整 ZIP，`download-ranges.log` 记录 Android 仓库 SHA-1 校验通过，`environment.txt`、`android-runtime.log` 记录运行环境和散列。早期尝试提取的可选 libbacktrace.so、libunwind.so 在镜像中缺失，最终使用镜像自带的 libcorkscrew.so。第二轮诊断额外使用 Debian armhf 的 strace 6.1-0.1 和 libc6 2.36-9+deb12u14，末轮不依赖这两个包。

## 复现及清理

在有该 SSH 配置的终端执行下列命令，可重建并验证末轮。脚本需能访问 Debian 和 Google Android 镜像源。依赖的下载地址、校验值、解包和启动顺序在 `commands.sh`、`fetch_android.py` 中。脚本保留本次结果，每次复现写到新的 `out/replay-*`。端口由系统临时分配，查看该轮的 `vm.json`。脚本只复现成功配置，诊断轮不自动重放。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-24/out/commands.sh'
```

本次实际分步执行，合并脚本已做语法检查，末轮 initramfs 重建散列相同。三轮 QEMU 均正常退出，`pgrep -a qemu-system` 已按工作目录及本任务三个 PID 核查，未操作服务器上的其他作业。已删除 `_work/`，包括镜像、提取文件、内存盘及临时缓存。见 `cleanup.log`。
