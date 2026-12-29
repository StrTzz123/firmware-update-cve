# B08-17 固件 QEMU 启动记录

2026-12-28 UTC，在 Tsinghua 远程 Linux 主机的 `~/lab_runs/B08-17` 完成。下文相对路径均从 `out/` 起算。主机端口只在对应 VM 运行期间有效。

## 结论

**能进入原厂用户态并运行摄像头应用，无法完成原机硬件初始化。** 采用 QEMU ARM virt 及 Debian 6.1 内核后，BusyBox init 作为 PID 1 执行了固件的启动流程。串口出现 shell 提示符，`ipcamera` 启动并绑定 UDP 13702。画面采集、硬件看门狗和板载存储不可用。原厂启动流程下未观察到 Web 服务，未取得管理页或可验证的升级入口。本次只发出 `GET /`，未提交升级或进行刷写。

| 阶段 | 来宾网络与远端主机回环转发 | 结果 |
| --- | --- | --- |
| 指定工具，仅根分区 | 192.168.0.1 的 80、443、8080 分别映射到 127.0.0.1 的 38507、53047、43943 | 只测 80。工具拉起 BusyBox httpd，GET / 返回 HTTP/1.0 404，判定 BootFail |
| 原厂内核两次早期启动 | 禁用网卡 | uImage 加载报错，解压后的 Image 未见串口输出 |
| 合并文件系统，执行原厂 init | 127.0.0.1:59111 → 192.168.0.1:80 | 3 次 GET / 连接被重置。来宾机 10.32、21.23、39.06 秒快照没有 HTTP 监听 |
| 延时复测，原厂阶段 | 127.0.0.1:38543 → 192.168.0.1:80 | 10.04、21.09、38.91、94.64 秒共 4 次快照，均未见 HTTP 监听，GET / 均被重置 |
| 同一延时 VM 的独立对照 | 沿用 38543 | 102.43 秒时人为启动的空目录 httpd 正在监听，GET / 返回与指定工具正文逐字节相同的 404 |

## 样本和解包

- `sample.fw` 长 12,540,852 字节，头部有 `OPSE`、`KU19080`。哈希和前 256 字节见 `sample.sha256`、`file.txt`。解包前后 SHA-256 一致，核验见 `integrity.txt`。
- `binwalk.log` 给出签名位置。读取各分段头部的小端长度及名称，按表中长度切分。厂商内核的 uImage 头标记压缩类型 3，数据从文件偏移 160 开始，实际为 XZ，解压后可见 Linux 4.9.84、`sstar,infinity6e` 字符串。
- `parts.txt` 为原始分段记录，`*.extract.log` 记录 unsquashfs 和 Jefferson 的输出。`layout.txt` 包含各文件、链接、ELF 头、ARM 属性、动态依赖、启动脚本、内核标识、QEMU 机型及合并前后关键文件的哈希。

| 分段 | 起始偏移（十进制） | 长度（字节） | 用途 |
| --- | ---: | ---: | --- |
| uImage | 96 | 1684960 | 4.9.84 ARM 内核 |
| rootfs | 1685108 | 2744320 | SquashFS XZ，挂载点 /，65 个普通文件，364 个链接 |
| miservice | 4429480 | 2306048 | SquashFS XZ，挂载点 /config，94 个普通文件，6 个链接 |
| customer | 6735580 | 5477536 | JFFS2，挂载点 /customer，97 个普通文件 |
| u-boot | 12213168 | 327680 | 保留在临时解包目录用于核对，未运行引导程序 |

`/customer/ipcamera` 为 6,477,904 字节的 ARMv7-A ELF32 小端动态程序，EABI5，硬浮点，解释器 `/lib/ld-linux-armhf.so.3`。BusyBox 和应用同为 armhf，根分区带 glibc 2.30。串口自报 `Vidi 250 Camera` 和 `V100-20240123-164422`（`console.log` 第 322、360 行）。

## 指定工具的判断

在 `~/IotAgentQemu` 中，以 iotverify 的 Python 执行 `emu_boot_probe.py --rootfs ~/lab_runs/B08-17/_work/rootfs --probe "GET /" --json ~/lab_runs/B08-17/out/boot.json`。标准输出及错误流见 `boot.log`。进程退出码 0 仅表示脚本正常结束，`boot.json` 记录 `ok=false`、`outcome=BootFail`、`boot_s=35.224`、`tcp_listening=true`。HTTP 响应共 231 字节，其中正文 124 字节。原始判断如下。

```text
HTTP 404 is not an accepted readiness status
```

`/usr/sbin/httpd` 链接到 `../../bin/busybox`。工具将这个 applet 作为候选 Web 服务启动。自带的 `rcS` 和 `demo.sh` 没有直接启动它。三个文件系统的已解出文件中未见常规 HTML 首页。工具的转发规则不能证明 443 或 8080 上有进程监听。旁路脚本 `watch_probe.py` 只读取本轮临时目录中 QEMU PID 和对应命令行，用 curl 对 38507 发出 GET /。最初两次超时，随后得到 404。证据见 `harness_qemu.txt`、`harness_curl.log`、`probe_watch.log`。指定工具退出时回收自己的 VM，未导出该轮串口和 netstat。下述串口与来宾快照由独立全系统启动采集。

## 全系统启动及限制

### 厂商内核

QEMU 10.2.1 的 ARM 机型列表中没有匹配的 Infinity6E 板型。用 `virt,highmem=off`、Cortex-A15、512 MiB、无网络分别检查原厂 uImage 和去头解压后的 Image，每次 12 秒。目的是先确认内核能否在 virt 上产生早期串口输出，这两次未附加根文件系统。两次均由 timeout 停止（124），`stock_console.log` 和 `raw_console.log` 均为 0 字节。`stock_qemu.log` 原文如下。

```text
Unable to load u-boot images with compression type 3
```

解压后的 Image 只在 `raw_qemu.log` 留下超时终止记录。原版内核面向厂商 SoC，设备树、地址布局和串口与 virt 板型可能不匹配。无串口输出不足以定位具体停机点。命令分别保存在 `stock_command.txt`、`raw_command.txt`。

### 兼容内核与原厂启动链

使用服务器已有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`、同版 virtio 模块和 QEMU TCG，2 vCPU、512 MiB。将解出的 miservice、customer 内容分别放在 initramfs 的 `/config`、`/customer`，这样即使原厂脚本挂载 MTD 失败，文件仍可访问。目录由内存文件系统承载，丢失了原始闪存的读写、分区和持久化语义。未伪造设备响应，未替换应用或其启动脚本。

`/lab/start` 是实验加入的前置脚本，挂载 devtmpfs，加载 virtio 模块，启用 lo 和 eth0，设置实验地址 192.168.0.1/24，启动只读状态采集，随后通过 exec 切换到固件的 `/sbin/init`。原厂 `/etc/inittab` 触发 `/etc/init.d/rcS`，再运行 `/customer/demo.sh`。内核串口与进程快照分别通过 ttyAMA0 和独立 virtio 串口保存。自建 VM 的用户网络开启 `restrict=on`，只将来宾 TCP 80 转发到远端主机回环地址。TCP 23 和 UDP 13702 均未转发。实验分配的 eth0 地址不代表真机的出厂设置。

| 观察项 | 结果与限制 |
| --- | --- |
| BusyBox、应用 | `guest.log` 可见 PID 1 init、`-/bin/sh`、`/customer/ipcamera` 和早期的 `/bin/ipcmonitor`。首轮最后一份快照已看不到 ipcmonitor。ipcamera 在两轮最终快照中仍存活 |
| TCP 23 | `:::23` 由 telnetd 监听。只据来宾 netstat 记录，未连接该端口 |
| UDP 13702 | `0.0.0.0:13702` 由 ipcamera 绑定，两轮均从第二份快照起可见。未进一步验证应用协议 |
| HTTP | 原厂阶段合计 7 次 GET / 均为 `curl: (56) Recv failure: Connection reset by peer`。快照无 TCP 80、443、8080 监听。接通回环转发端口不代表来宾上有服务器 |
| 硬件及升级 | 4.9.84 模块无法装入 6.1.0-50-armmp。缺少 MTD、看门狗、MI 多媒体、IMX577 和 USB 摄像头设备支持，未建立视频流。包中 `/customer/update/version.txt` 长度为 0，未验证真实设备的升级方式、持久写入或重启切换 |

串口关键原文摘自 `console.log` 第 213–215、257–258、309–316、390–422 行，完整上下文以日志为准。

```text
mount: mounting /dev/mtdblock3 on /config failed: No such device
mount: mounting mtd:customer on /customer failed: No such device
sensor type: imx577
[    8.052697] mi_sys: version magic '4.9.84 SMP preempt mod_unload ARMv7 thumb2 p2v8 ' should be '6.1.0-50-armmp SMP mod_unload modversions ARMv7 p2v8 '
insmod: can't insert '/config/modules/4.9.84/mi_sys.ko': invalid module format
[HAL_WTDOG][WatchDog_Enable]-55: WatchDog_Enable(): open /dev/watchdog error!
Could not open mtd device: /dev/mtd5
MI_SYS_Init error code:-1
[sensor] failed to open /dev/mi/sensor!(Bad file descriptor)
[KSCodecStart:1249] start stream 0 fail
UsbFactoryBurnFail
```

### 转发对照与证据边界

延时复测的前四次快照结束后，在来宾空闲的 80 端口上临时运行 `/usr/sbin/httpd -f -p 80 -h /lab/empty`，让它服务一个空目录。第五次快照才出现 `290/httpd`。同一回环转发规则立即收到 404。工具 JSON、旁路 curl、空目录对照的响应正文完全相同，见 `evidence_check.txt`。这验证了转发链路，也说明单凭 404 无法确认管理界面已启动。对照结束后立即停止临时 httpd 并关闭 VM。硬件差异和采样窗口限制了结论，不能据此断定真机没有 Web 或升级功能。

## 日志、复跑与清理

- 首轮完整启动的原始文件为 `console.log`、`guest.log`、`qemu.log`、`curl1.log` 至 `curl3.log`。`netstat.txt` 和 `dmesg.log` 从独立采集通道原样截取。`probes.txt` 合并指定工具期间的 curl 及本轮输出。`vm.json`、`qemu_command.txt` 记录 PID、端口、curl 与 QEMU 命令和退出状态。
- `extended/` 保存第二轮同名文件，`curl1.log` 至 `curl4.log` 是原厂阶段，`curl5.log` 专属人工对照。`extended/probes.txt` 开头复用了首次工具期间的 curl 记录。两轮 QEMU 均由来宾执行 poweroff 正常退出，串口分别在 42.10 秒、110.46 秒出现 Power down。
- `commands.sh` 按执行顺序整理命令，配套 `watch_probe.py`、`guest-init.sh`、`observe.sh`、`control.sh` 和 `run_virt.py`。复跑时在本任务的 `out/r.XXXXXX/` 内单独建目录，复用原样本和工具，端口由系统重新分配。脚本经过语法检查，原始各阶段已逐步执行，未额外整套重跑归档脚本。
- 全程串行启动本任务 VM，按任务路径筛选 `pgrep -a qemu-system`，没有终止服务器上其他任务。结束时确认本任务无残留进程并删除 `_work/`，见 `cleanup.txt`。两次开机测试都在临时内存文件系统中进行，未改写 `sample.fw`。

复跑命令如下。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-17/out/commands.sh --replay'
```
