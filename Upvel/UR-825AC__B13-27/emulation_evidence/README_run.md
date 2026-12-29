# B13-27 · Upvel UR-825AC 固件仿真记录

2026-12-28，清华 Linux 服务器 Tsinghua，服务器时间 UTC+8。通过 `ssh -o BatchMode=yes Tsinghua` 进入，工作目录为 `~/lab_runs/B13-27/`。本文文件名相对其中的 `out/`。

**结果**　第二轮 QEMU 全系统仿真跑到了 `UR-825AC login:`。固件的 BusyBox init 作为 PID 1 运行，原厂 `rcS` 返回，Boa 提供了两个可读取的 HTML 页面。第一轮的 `boot.json` 保留了原始 `BootFail` 结果。两轮串行执行，均已结束。

可用于检查 Web 入口和语言选择页的 HTTP 兼容性。实际启动使用替代内核、仿真网卡和易失性配置。未登录，未上传或写入升级包，未验证升级、持久化或重启后的行为。

## 页面与服务

第二轮在服务器本机将 `127.0.0.1:38977` 转发至访客机 `192.168.0.1:80`。共发出两次 GET，Host 为 `192.168.0.1`。请求由 curl 发出，未经过代理。QEMU 用户网络启用 `restrict=on`。

| 路径 | 实测状态 | 正文 | 证据 |
| --- | --- | --- | --- |
| `/` | HTTP/1.1 200 OK | 487 字节，标题 Wireless Router。HTML meta refresh 指向 index.htm | `probes.txt`、`probes.stderr` |
| `/index.htm` | HTTP/1.1 200 OK | 2,090 字节，标题 Upvel UR-825AC Router，含语言选择 | `index-htm.txt`、`index-htm.stderr` |

两次响应头均标识 `Boa/0.94.14rc21`。两个正文长度均与 Content-Length 一致，根页面正文与解包的 `web/index.html` 逐字节相同。语言选择页为单独请求。只验证了 HTTP 响应，未执行浏览器脚本。原始响应头和正文保存在 .txt，curl 请求与诊断信息保存在 .stderr。

| 访客机套接字 | 进程与 PID | 宿主机转发 |
| --- | --- | --- |
| TCP `0.0.0.0:80` | boa 482 | 127.0.0.1:38977 |
| TCP `[::]:23` | telnetd 457 | 无 |
| TCP `[::]:9100` | p910nd 470 | 无 |
| UDP `0.0.0.0:5355` 和 `[::]:5355` | llmnrd 477、478、479 共享套接字 | 无 |

除 HTTP 外仅记录套接字，未测试对应协议。固件 BusyBox 返回 `netstat: applet not found`。因此 `gueststat.go` 在访客机读取 /proc/net 下的 tcp、tcp6、udp、udp6 表，按 socket inode 关联进程。TCP 以状态 0A 判定监听，UDP 记录绑定。原始表、进程、接口、路由均在 `netstat.txt`，它是 `console.log` 第 357–422 行的原样截取。宿主机 ss 见 `host-ss.txt`、`ss-after.txt`。

## 样本与解包

- `sample.fw` 共 6,974,500 字节。SHA-256 为 `d677f04d03b98b1382ee2be9c43c17afd3e462efebe6d76768e572a0e2d15560`。运行前后校验一致。
- `binwalk.txt` 显示偏移 0x2818 的 LZMA 段。解压得到 4,559,780 字节，内含 Linux 2.6.30.9 和 RTL819xD 标识。偏移 0x149C22（1,350,690）为 SquashFS 4.0，LZMA 压缩，文件系统大小 5,620,925 字节。版本与工具信息在 `platform.txt`。
- 服务器上的 unsquashfs 4.7.5 可读取超级块，列目录时报 `Filesystem uses lzma compression, this is unsupported by this version`，详见 `superblock.txt`、`squashfs-list.txt`。从偏移切出镜像后用 7z 解包。7z 报尾部有 2 字节额外数据，解包退出码 0，原文见 `extract.log`。
- `restore.py` 校验 1,279 个条目并依照 7z 的 Mode 恢复权限及 122 个符号链接。另有 808 个普通文件、58 个目录、264 个块设备和 27 个字符设备。移除 7z 产生的空设备占位文件，访客机用 devtmpfs。宿主机未创建设备。
- `layout.txt` 含文件清单、链接目标、主程序 file 与 readelf 结果。BusyBox、boa、flash、sysconf、image_upgrade 均为 ELF32 大端 MIPS-I、o32，解释器为 `/lib/ld-uClibc.so.0`。SquashFS 自身的字节序不能用来判定用户程序架构。

## 启动过程

### 1 · 原探测器

从 `~/IotAgentQemu` 执行提供的 emu_boot_probe.py，参数见 `commands.sh`。通过环境变量指定 `qemu-log.py`，为同一串口加日志并限制用户网络出站。探测器和框架源码保持原样。启动参数见 `harness-argv.txt`。

`boot.log` 与 `boot.json` 记录 mipseb、uClibc、/bin/boa、35.708 秒、host_port 41423。探测器进程退出码 0，业务结果为 `BootFail`。宿主机 41423、49493、41203 分别转发到 80、443、8080。访客机报告 `no TCP listener on guest port 80`，探测得到 `ConnectionResetError: [Errno 104] Connection reset by peer`。另一次 curl 返回 56，见 `harness-ss.txt`、`harness-curl.txt`。

`harness-console.log` 第 186、288 行显示框架从 /web 直接执行 Boa，随即报 `Could not open boa.conf for reading.`。固件的 `/etc/boa/boa.conf` 指向 `/var/boa.conf`，由 `/bin/startweb` 从模板复制。直接启动缺少这一步。第二轮能观察到生成的 9,576 字节配置文件。

### 2 · Malta 全系统启动

使用 qemu-system-mips 10.2.1、Malta、24Kf、单核 TCG、256 MiB RAM、Linux 4.19.0-21-4kc-malta、PCnet。内核及配套 mii.ko 和 pcnet32.ko 来自 `~/datasets/kernels/mipseb/`。未运行设备原厂引导加载器或 RTL819xD 内核。

1. `mkinitrd.py` 把恢复的 rootfs 打包为 newc.gz。仅在镜像内给 inittab 的原始 sysinit 之后增加诊断脚本。保留原始 rcS、getty 和固件程序。镜像清单摘要与哈希见 `initramfs.log`。
2. `pre-init.sh` 挂载 devtmpfs、加载网卡模块，并在访客机内存中创建全零的 16 MiB 普通文件 `/dev/mtdblock0` 供默认配置初始化，随后 exec 原厂 `/bin/init`。此文件不具备真实 MTD 的擦写和分区语义。
3. 串口第 151、217、286 行分别记录交接给 init、`sysconf init gw all` 和 rcS 返回。第 238、290 行出现两次 Boa 启动，最终由 PID 482 监听。第 335 行显示补配网络前已存在 TCP 80 监听。
4. rcS 返回后 eth0 缺少 IPv4，未出现 br0。`after-rcS.sh` 重新配置 eth0 为 192.168.0.1/24，lo 为 127.0.0.1。第 423 行为取样完成标记，第 425 行出现登录提示。约 27.2 秒后执行 HTTP 请求。`malta-argv.txt` 为完整 QEMU 命令，`malta.log` 含时刻、PID、curl 命令、大小和返回码。结束时控制程序主动发送 SIGTERM，QEMU 退出码 0，见 `qemu.stderr`。

### 未完成的硬件初始化

- 原厂模块针对 `2.6.30.9 RLX 32BIT`，Malta 内核拒绝加载，串口共有 19 次 `invalid module format`。未观察到无线接口、eth1 或 br0。多项 RTL 专用 /proc 节点缺失，miniigd 报 `Failed to get internal_if IP. EXITING!`。
- `/dev/mtd3` 打开失败，flatfsd 断言中止。无法从 `/dev/mtdblock8` 还原 hwstring，配置签名无效后触发默认值初始化。backuphw 进程收到 SIGSEGV。/dev/mtdblock1、/dev/mtdblock3 缺失，固件的分区校验未完成。上述错误未阻止 init 继续启动。原文见 `console.log` 第 153–215、241–285 行。日志含 NUL 字节，查找时可用 `grep -an`。
- 诊断脚本中的 `grep -E` 在精简 BusyBox 上报参数错误，仅影响配置行显示。模板配置摘录见 `platform.txt`，监听和响应由独立记录验证。

## 复核与清理

以下命令在 Tsinghua 的 `~/lab_runs/B13-27` 下运行。已执行证据复核与离线重建。完整运行路径按本次分步操作整理，未另起虚拟机重复整轮。

```bash
bash out/commands.sh --verify    # 仅复核本次结果
bash out/commands.sh --prepare   # 重新解包并比对 initramfs，不启动 QEMU
bash out/commands.sh --run       # 顺序执行探测器及 Malta，使用新端口
```

重建与重跑使用独立的 `out/r.XXXXXX/out/` 目录，结束清理对应的 _work。首次离线复建发现 Go 诊断程序源码的路径变化会改变构建 ID，改为从固定路径编译后，镜像大小和 SHA-256 与启动时完全一致，见 `rebuild.txt`。本次复建的临时副本已清理。原始运行目录中的 _work 已删除。

`verify.txt` 记录响应及串口交叉校验。`cleanup.txt` 记录 PID 2036160、3446872 退出、端口释放、样本校验及目录清理。通过 `pgrep -a qemu-system` 按工作目录复核，`pgrep-final.txt` 为空。共享服务器上的其他 QEMU 未操作。原始串口日志可能含固件自动生成的配置值，文件权限仅限当前账户。
