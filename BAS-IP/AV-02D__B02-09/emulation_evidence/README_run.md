# AV-02D 3.14.2 固件启动记录

2026-12-28，Tsinghua 服务器，时间为 UTC+8。所有操作均从 `ssh -o BatchMode=yes Tsinghua` 进入，工作目录为 `~/lab_runs/B02-09/`。本目录的 `04-web/` 是最终实测记录。

**结论**　QEMU 全系统仿真已运行原厂应用启动链和 Web 服务。`desktop -b` 在 TCP 80 提供 `Panel web interface`，两次 `GET /` 均返回 `HTTP/1.1 200 OK`，1551 字节正文逐字节匹配样本 `http/index.html`。`upgrade` 监听 TCP 9800。没有发起升级、登录、上传或写入配置，也没有用浏览器执行整个前端。原厂内核、Android 系统分区及板级外设不全，无法据此确认整机启动、视频、对讲或升级流程可用。

## 最终实测

最终一轮于 22:37:19 启动，22:38:39 退出，宿主耗时 79.38 秒。QEMU 进程用 `restrict=on` 隔离网络，只将 `192.168.1.90:80` 映射到远端 Linux 的 `127.0.0.1:36081`。该映射随关机释放。`host-ss.txt` 显示监听者为本次 QEMU，`netstat.txt` 显示来宾内实际监听者。两者分别核对，避免把提前建立的宿主转发当作 Web 就绪。

| 来宾运行时间 | 原始证据 | 观测 |
|---|---|---|
| 4.32 秒 | `console.log` 第 193 行 | Linux 启动自建 `/init` |
| 10.85 至 12.18 秒 | 第 237、296、302 行 | `prepare-fs` 确认数据盘挂载，存储就绪，原厂脚本启动 `monitor` |
| 27.67 秒 | 第 401、485 行，`04-web/early-80-root.curl` | 首次记录未见 TCP 80，curl 返回 `(56) Recv failure: Connection reset by peer` |
| 46.22 秒 | 第 549、633 行，`04-web/settled-80-root.http` | `desktop` 已监听 80，首页和三个页面引用的资源均响应 200 |
| 65.47 秒 | 第 663、747 行，`04-web/repeat-80-root.http` | 同一组服务仍运行，首页再次响应 200 |
| 76.05 秒 | 第 768 行，`04-web.log` | 来宾主动关机，QEMU 退出码 0 |

第 27.67 秒至 46.22 秒之间是本次观测到的 Web 就绪区间。后续测试可等待 `GET /` 返回 200 并核对正文，再开始 UI 检查。

### 监听端口和网络接口

`eth0` 为 `192.168.1.90/24`，`lo` 为 `127.0.0.1`。下表取后两次 `netstat -lntup` 的稳定记录，端口号来自来宾。除 Web 外没有向服务发送协议请求。

| 进程和 PID | TCP 监听，0.0.0.0 | UDP 绑定，0.0.0.0 | UDP 绑定，127.0.0.1 |
|---|---|---|---|
| `desktop` 182 | 80 | 8300、8420 | 9801 |
| `dnake_nvs` 199 | 81、8554 | 3702 | 9870 |
| `upgrade` 191 | 9800 | 无 | 9803 |

`monitor` 159 在首个快照还绑定了 UDP 43667，后两次未见该端口。日志将 8554 标为 RTSP，未验证音视频传输。未判定 81 的应用协议。最终三次采样均未看到 TCP 443。`prepare-fs` 的 watch 和 run 进程均在。

### HTTP 原始结果

| 请求 | 状态 | 正文字节数 | 与样本 `http/` 比较 |
|---|---|---:|---|
| `GET /`，两次就绪后探测 | 200 | 1551 | 与 `index.html` 一致 |
| `GET /manifest.json` | 200 | 421 | 一致 |
| `GET /css/app.5a73c6c0.css` | 200 | 2828 | 一致 |
| `GET /static/device.js` | 200 | 29 | `DEVICE_MODEL` 都是 `av02d`，样本用单引号，响应为双引号 |

`verification.json` 保存响应正文与样本原文件的 SHA-256 和直接比较结果。`probes.txt` 按阶段汇总 curl 命令、标准错误和输出，`04-web/*.http` 与 `04-web/*.curl` 分别原样保存 `curl -sSvi` 的标准输出与标准错误。过早探测的空 `.http` 文件对应连接重置。

## 样本与仿真条件

- `sample.fw` 长 24,891,596 字节，SHA-256 为 `da34bf50acadb80c2d8226898b43b53104d2e39d7c6b815bf96c9c3597a94cdf`。CramFS 小端，文件系统长 24,891,392 字节，尾随 204 字节。7z 提示 `There are data after the end of archive`，解包成功。CramFS CRC32 计算值和头部值均为 `0xafad9e36`。未改动原样本或解析尾部含义。
- 7z 列出 813 个文件、49 个目录。`metadata.py` 依据 CramFS inode 恢复执行权限和三个符号链接。初版只预期一个链接，断言错误见 `metadata-initial-error.log`，修正结果见 `metadata.log`。`layout.txt` 包含文件树、主程序 `file`、`readelf -h`、依赖、模块版本和原厂启动脚本。`archive-list.txt` 与 `unpack.log` 是 7z 输出。
- 这是挂到 `/dnake` 的应用分区，缺少独立系统启动需要的内核、`/system/bin/linker`、Android 基础库和系统 init。主程序是 32 位小端 ARM EABI5，`desktop` 标记 Android 19，`drv/disp.ko` 针对 3.4.39 ARMv7 构建。
- 使用服务器 `qemu-system-arm` 10.2.1，`virt,highmem=off`、Cortex-A15、2 vCPU、768 MiB、TCG。内核来自 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。Debian 6.1.176-1 armhf 包提供 ext4、Binder 等缺少的模块，包内内核经 `cmp` 与服务器内核完全一致。virtio 模块取自服务器同目录。`qemu-command.txt` 为实际参数。
- 只在工作区解包公开的 Debian armhf 工具包和 Google Android API 19 ARM 模拟器镜像，未向宿主系统安装软件。`android.py` 使用 `debugfs` 读出 linker、mksh、logwrapper 及所需 Bionic 库。`runtime.log`、`ext4.log`、`android.log`、`trace-tools.log`、`net-libs.log`、`zone.log` 和 `dependencies.sha256` 记录下载地址、选定的文件及校验值。
- BusyBox initramfs 启动 `/init`，挂载 proc、sysfs、devtmpfs 等，为 Android 19 准备空属性区。新建 192 MiB 空白 ext4 虚拟盘，`/dev/block/nandf` 指向 `/dev/vda`，由 `mount.ext4` 包装命令挂载。每次新建数据盘，不使用真实设备数据。用 Android mksh 的 `-x` 执行原样 `/dnake/bin/init.rc`。Web 由该脚本拉起的 `monitor` 启动，未启用注释掉的 `mini_httpd`，未使用代替固件的静态服务器。
- 来宾副本省略 `bin/.ssh`、`dropbear` 和 `scp`，避免启用远程登录。原脚本最后仍调用 dropbear，所以 `console.log` 第 353–354 行出现 `dropbear: not found` 和 `init.rc rc=127`。此时后台的 `monitor` 已启动。该退出码与 QEMU 的退出码、Web 探测结果分别记录。

## 启动排查经过

1. 按指定工作目录和命令先运行 `emu_boot_probe.py`。`boot.rc` 为 1，`boot.log` 输出 `armel`、`libc=unknown`、`bus_mode=none`、`NoWebDaemon`。脚本在启动 VM、分配 host_port 和处理 `--json` 之前返回。`boot.json` 是验证有效后从标准输出原样复制的 JSON，没有添加手工启动结果。工具在 `sbin` 和 `usr/sbin` 查找 `mini_httpd`，样本位于 `bin/mini_httpd`，真正启动的 HTTP 服务嵌在 `desktop` 中。
2. `01-stock/` 中 Linux 和 virtio 启动，Android mksh 报 `Segmentation fault`，`init.rc rc=139`。该轮 BusyBox 的 `netstat` 不支持 `-p`，不能从该轮表格判断监听者。
3. `02-diagnose/` 中 BusyBox sh 验证了 ext4 挂载。对 mksh 启动做系统调用跟踪，`/dev/__properties__` 打开返回 `ENOENT`，随后 `SIGSEGV`。这轮 net-tools 缺 `libselinux.so.1`，回退到 BusyBox `netstat -lntu`。后续补齐依赖。上一轮还未退出时，进程锁阻止了下一轮启动，原文在 `lock-rejection.log`，未创建并发 VM。
4. `03-bionic/` 中补上空的 128 KiB Android 属性区后，mksh、`prepare-fs`、`monitor` 及主要进程启动。固件把预设的 `10.0.2.15` 改成 `192.168.1.90`，原转发目标不再匹配，curl 退出码 28。后一次采样已有 `desktop` 监听 80，未触发该轮备用的手动启动分支。
5. `04-web/` 中按实际地址配置网段和转发，补充 Android 时区数据，删去手动启动分支，仅转发 TCP 80。分三次采集，得到上表结果。各轮命令、串口、进程、监听、HTTP 及 QEMU 标准错误在相应子目录，宿主时间和进程退出状态见同名 `.log`。顶层主要日志是末轮副本。

## 仍受限的部分

- 原厂 3.4.39 模块加载到 6.1.0-50-armmp 时报告 `invalid module format`。显示、GPIO、音频、摄像头与 Wi-Fi 等驱动不可用，来宾缺 `/dev/fb0` 和 `/dev/watchdog`。版本错误可见 `console.log` 第 244–246 行及后续记录。
- `dnake_media` 通过 `libaw_api.so` 依赖缺失的 `libcedarxplayer.so`，多次启动均报 `CANNOT LINK EXECUTABLE`，见第 374 行等。未观察到常驻 `dnake_talk`。未构造板级设备或伪造媒体成功结果。
- Android 的 `stop`、`setprop` 及完整系统服务缺失，空属性区只支持这次启动需要的基础读取。限制联网时也观察到 MQTT、时间同步等错误。以上限制不影响本次已核实的首页响应。
- 原始串口可能含固件自身输出的敏感配置。保留在服务器，日志权限为仅文件所有者可读写，外发前应脱敏。

## 复现与清理

从工作站运行下面的命令即可在同一服务器复现自动探测与最终方案。依赖下载需要网络。脚本使用新的 `out/replay-*` 目录，拒绝复用现有 `_work`，结束后清理自身临时文件。`commands.sh` 调用同目录的辅助脚本，需一起保留。

~~~sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-09/out/commands.sh'
~~~

每轮用进程锁、独立 PID 文件和受限时间的子进程管理，均由来宾主动关机。`cleanup.log` 记录 `pgrep -a qemu-system` 按本任务目录和进程筛选的检查、临时目录删除及输入校验。其他任务的虚拟机未操作。`rebuild-check.log` 记录最终辅助脚本重新解包、构建并比较来宾目录的结果。`SHA256SUMS` 用于核对本次留存文件。

