# B13-23 固件 QEMU 启动记录

2026-12-28，清华服务器 `manakaao`，时间按服务器 UTC+08:00 记录。工作目录为 `~/lab_runs/B13-23/`，下列相对路径以 `out/` 为起点。

## 结论

**部分启动，Web 未就绪。** 使用通用 ARM 内核和适配过的启动脚本，能够进入原厂 BusyBox init，执行到串口 `Login:`，观察到 `pc`、`cspd` 和 `getty`。未进行登录。保留原厂启动脚本的对照组在板卡 VID 初始化期间主动重启。原厂内核在 QEMU virt 上未获得可见的启动日志。

在 14 份完整的自建客机监听快照中没有看到 TCP 或 UDP 监听项。首轮工具的就绪检查也未发现客机 80 端口监听。另用服务器上的 curl 向本机 QEMU 转发端口发送 16 次 `GET /`，均返回退出码 56、0 字节。没有 HTTP 状态行、响应头或页面内容。未观察到可用的 Web 或升级接口，未上传固件或执行升级。这里只验证了根路径和客机的实际监听状态。

## 启动对照

本任务共顺序执行七次 QEMU 全系统启动，每次结束后才启动下一次。表中端口均为当时在服务器 `127.0.0.1` 上临时分配的 TCP 转发端口。宿主机 `ss` 中监听的是 QEMU。自建联网客机使用 `eth0 10.0.2.15/24` 与 `lo 127.0.0.1`，只转发到客机 80。所有联网轮次均使用 `restrict=on`。

| 记录位置 | 启动配置 | 回环端口 | 观察结果 |
|---|---|---|---|
| [boot.json](boot.json) 和 [boot.console.log](boot.console.log) | 原工具，ARM 通用内核 | 59383 → 80，58827 → 443，59313 → 8080 | 工具识别 `/bin/httpd`。44.481 秒后报 `BootFail`。curl 另测 1 次 |
| [native](native/console.log) | 通用内核，原厂 `/init`、`inittab`、`rcS` 完整保留，单核 | 37685 | 运行到 `S99modules`，约在内核时间 21.38 秒重启。curl 1 次 |
| [virt](virt/console.log) | 跳过缺失设备相关脚本，单核 | 41309 | 看到登录提示、pc、cspd。130 秒观察上限内仅截获部分 netstat。另存 1 次 [curl](virt/early.curl.log) |
| [dual](dual/console.log) | 同上，双核，调整客机实时调度预算 | 35349 | 自动启动后及手动启动 httpd 后取样，共 4 次。最后一次客机运行时间 72.34 秒 |
| [stock](stock/qemu.txt) | 样本自带 Linux 4.1.25+ zImage，QEMU virt 设备树，双核，无网络 | 无 | 20 秒超时，退出 124，串口 0 字节。无法由此定位原厂内核的具体停滞点 |
| [pon](pon/console.log) | 双核，额外为板卡程序提供 GPON 模式读数 | 60043 | 到达登录提示，手动启动 httpd、httpds 仍退出。5 次取样，最后一次客机运行时间 87.11 秒 |
| [boardread](boardread/console.log) | 以 dual 为基础恢复 rcS 中的原厂 setmac 读取 | 42065 | `/tagparam/paramtag` 为零字节。4 次取样，httpd 退出 1 |

首轮工具将客机 eth0 配为 `192.168.0.1`。其串口曾显示辅助进程 `busd` 的两个本地 Unix 套接字 `/vendor_root/var/cfm_socket`、`/vendor_root/var/busd_ctl.sock`，均不属于固件网络服务。首轮 `boot.exit` 为 0，实际可用性见工具的 JSON 字段。

```text
"outcome": "BootFail"
"reason": "no TCP listener on guest port 80"
"error": "ConnectionResetError: [Errno 104] Connection reset by peer"
```

## 阻塞点与证据

1. **原厂流程遇到板卡和存储差异。** [native/console.log](native/console.log) 第 193–272 行记录了 MTD 挂载失败、模块版本不兼容、无法打开板卡设备、缺失 PON 模式。第 325 行可见 `sismac 2 32772`，对应 `S99modules` 第 93 行。第 377–384 行打印 VID 差异并重启。`-no-reboot` 让 QEMU 随之退出。

```text
mount: mounting /dev/mtdblock2 on /tagparam failed: No such device
insmod: can't insert '/kmodule/bspdriver.ko': invalid module format
Open zxicvid_dev failure!
Flash VID get : 0(EPON: 0GE 0FE 0POTS 0WIFI 0CATV 0USB)
TAG VID get : 8193
Vid read from flash not equal tags saved, maybe flash bad block, save to flash again.
Requesting system reboot
[   21.382806] reboot: Restarting system
```

2. **通用内核能运行用户态，缺失板卡外设。** 样本设备树标识 ZTE ZX279128、双 Cortex-A9，QEMU 机器列表中没有对应板型。原厂驱动要求 4.1.25+ 等版本，通用内核为 6.1.0-50-armmp。`/proc/mtd` 只有表头。另见 overlay 挂载失败、`/usr/bin/dbus-uuidgen: not found`、iptables 表不可用和 `mac_legal_check failed`。客机仍创建了 `db_user_cfg.xml`、`db_backup_cfg.xml`。这些异常不能单独证明某一项就是 Web 退出原因。

3. **显式补充 PON 模式仍不能启动 Web。** [dual 第 626–633 行](dual/console.log) 报下列错误。对照组 [pon 第 235–240 行](pon/console.log) 记录了读取值 `ponmode: 8`。该组未再出现相同的 GetPonMode 报错，但从 `/`、`/home/httpd` 启动 `/bin/httpd`，从 `/home/httpd` 启动 `/bin/httpds` 都退出 1，详见第 618–628、689–695、751–757 行。附近仍有多项参数缺失。恢复原厂读取的 [boardread 第 242–247、708–716 行](boardread/console.log) 也未启动 Web。当前证据可确定服务未常驻，无法唯一确定它退出所缺的资源。

```text
Open /proc/capability/ponmode fail!
[f_output_menuJSArray] GetPonMode return error!
B13 httpd returned 1
```

## 样本、解包与仿真差异

- `sample.fw` 共 28,218,576 字节，SHA-256 为 `6849c5c9abdd658678645131d6b8e34511f9d356e4a150f63b080a791103dac1`。`file` 对外层报告 `OpenPGP Public Key`。依据 [binwalk](binwalk.txt)、[内核头与数据 CRC](kernel.txt) 以及 [UBI 卷信息](ubi.txt) 定位实际结构。
- 偏移 480 处为 uImage，544 处为 ARM zImage，3,836,800 处为设备树。偏移 3,842,992 起连续 184 个 131,072 字节的 UBI 擦除块，截取 24,117,248 字节后用 ubi-reader 解包。根目录为 `_work/extracted/1637422566/rootfs`。
- [layout.txt](layout.txt) 含完整 UBIFS 索引与主程序 `file`、`readelf -h/-A/-d` 输出。含根目录共 1,691 项，其中普通文件 1,066 个，目录 96 个，符号链接 369 个，块设备 60 个，字符设备 100 个。BusyBox、pc、cspd、httpd、httpds 均为 ARMv7 32 位小端 EABI5、soft-float，解释器 `/lib/ld-uClibc.so.0`。Web 文件位于 `/home/httpd`。
- 非特权解包产生 160 条 `DEV Fail: [Errno 1] Operation not permitted`，原文见 [extract.log](extract.log)。直接从 UBIFS 索引核对普通文件长度、恢复宿主副本需要的执行位，按原始模式、属主和设备号构造 newc。设备节点仅存于客机归档内，不能替代真实的 MTD、PON 和板级驱动。
- 首轮按指定目录和原脚本执行。通过 `IOT_QEMU_ARM` 指向 [包装脚本](qemu-system-arm)，为用户态网络启用隔离，镜像串口到文件。脚本参数见 [probe.sh](probe.sh)，实际命令见 [boot.qemu.txt](boot.qemu.txt)。未改动原脚本或 IotAgentQemu 仓库。
- 自建通用内核轮次用 `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M` 和 TCG。`/lab/early` 加载四个匹配内核的 virtio 相关模块、配置 NIC，在后台启动观测脚本后将 PID 1 交给原厂 `/init`。采集脚本在指定轮次另行启动原厂 Web 程序。所有客机文件系统改动均在内存中。
- [virt/rcS.diff](virt/rcS.diff) 记录跳过板级驱动脚本和无设备的 MTD10、MAC 读取，按原脚本的 GPON 分支设置模式 8。dual、pon、boardread 使用双核，客机 `sched_rt_runtime_us` 从 950000 改为 350000，以便正常调度采集进程。pon 通过 [board.sh](pon/board.sh) 在客机内给 pc 和 Web 程序建立单独的 chroot 视图，映射原目录并提供 PON 模式。该视图的 proc 目录只映射部分条目，采集仍读取真实客机 proc。boardread 使用 [独立差异](boardread/rcS.diff)，保留原厂 MAC 读取。未修改固件 ELF，也未另起替代 Web 服务。

## 文件和复现

- [console.log](console.log) 和 [ss.txt](ss.txt) 为 pon 轮次原样副本。[netstat.txt](netstat.txt) 汇总客机监听记录，[probes.txt](probes.txt) 汇总首轮输出和 curl 记录，[runs.json](runs.json) 收录各轮次参数与返回结果。每轮目录保留原始串口、QEMU 标准错误、实际命令和可用的进程、网络快照。串口中多进程输出可能穿插，`*.curl.log` 是 curl 原始 stderr，`*.curl.raw` 是原始 stdout，本次均为空文件。
- [virt/after-run.stderr](virt/after-run.stderr) 中的 `virt: command not found` 发生在该轮 QEMU 退出、结果已保存之后。当时我更新了运行中的外层启动脚本，导致 shell 读取到多余命令。已修正脚本，之后的双核轮次正常完成。[pack-check.txt](pack-check.txt) 记录五种 initramfs 重建哈希校验。native 组用 stock 轮次重新打包的同一原厂脚本配置作比对。
- 在客户端执行下方命令可重新运行。脚本使用服务器上的现有工具和内核，写入独立的 `out/replay-*`，结束清理本次临时目录。端口由系统分配，时间和 PID 会变化。原始分步命令已运行，整理后的整套脚本完成了语法及镜像重建校验，未再从头运行全部七轮。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-23/out/commands.sh'
```

[platform.txt](platform.txt) 保存工具版本、内核与模块哈希、设备树摘要、QEMU 板型和原始启动路径。[cleanup.txt](cleanup.txt) 记录样本复核、`pgrep -a qemu-system` 核对和 `_work/` 删除结果。仅处理本任务启动的进程。
