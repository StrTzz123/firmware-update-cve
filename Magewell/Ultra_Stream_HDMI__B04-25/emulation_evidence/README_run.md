# B04-25 固件全系统仿真记录

**Rev E 已在 QEMU ARM 全系统环境中启动至原厂 BusyBox 登录提示，Web 首页可访问。** 最终一轮的 `GET /` 两次返回 200。首页、CSS 和三个 JavaScript 文件与固件逐字节一致。使用了通用 ARM 内核和原厂用户空间。原厂内核启动、板级设备和持久化升级仍未验证成功。

测试服务器为 Tsinghua（Linux x86_64），目录为 `~/lab_runs/B04-25/`。服务器运行时间为 2026-12-29 00:13:36 至 00:19:51（UTC+8，含解包和清理）。来宾的 HTTP 日期用 GMT，串口中的内核时间和 `/proc/uptime` 用启动后秒数。下文文件名均相对 `out/`。`previous/` 是开始前已有的记录，仅作备份。

## 能复现的 Web 行为

最终一轮见 `result.json`。QEMU PID 3652017，来宾 `eth0` 地址为 `10.0.2.15`。宿主机只在 `127.0.0.1` 临时转发，表中端口已随 QEMU 退出释放。

| 来宾监听 | 进程 | 本轮宿主 TCP 端口 | 实测 |
|---|---|---|---|
| TCP 80，所有 IPv4 地址 | sbox，PID 364 | 54165 | `GET /` 两次 200，`Server: Magewell Embedded HTTP Server`，均为 749 字节 HTML，标题 Ultra Stream |
| TCP 8070，所有 IPv4 地址 | sc-control，PID 467 | 39835 | `GET /` 返回 200，14,284 字节 HTML，页面文字 SC CONTROL |
| TCP 8080，所有 IPv4 地址 | nginx 1.25.3，PID 358、361 | 60373 | `GET /` 返回 404，`GET /download/index.html` 返回 200，749 字节，响应标为附件 |
| TCP 2019、2020 | sbox | 无 | 只核对监听及进程 |
| TCP 22，127.0.0.1 | Dropbear | 无 | 只在来宾回环监听 |
| UDP 1900、2538 | sbox | 无 | 1900 绑定 0.0.0.0 和 10.0.2.15，2538 绑定 10.0.2.15 |
| UDP 323 | chronyd | 无 | 绑定 127.0.0.1 和 ::1 |

最终来宾未见 443 监听。`host-ss.txt` 只证明 QEMU 在服务器上开启了转发。来宾的 `netstat-early.txt`、`netstat.txt`、`netstat-late.txt` 分别对应约 18.12、25.82、55.44 秒。后两次结果完全相同。原厂 BusyBox 的 netstat 不支持 `-p`，故使用 `netstat -lntu`，再把 `/proc/net/{tcp,tcp6,udp,udp6}` 的 inode 与进程文件描述符对照。两次原始数据见 `sockets.txt`、`sockets-late.txt`，对应表见 `listeners.tsv`。

`probes.txt` 按顺序保存 curl 命令、响应、错误及退出码。每条响应另存为 `*.http`（包括响应头和完整正文），错误流为同名 `*.stderr`。`root80.http`、`root80-late.http`、`root8070.http`、`root8080.http` 和 `index8080.http` 是主要入口。`qemu-run.txt` 包含启动参数、实际 URL、时间及退出过程。原始响应保留设备返回的 Cookie，文件权限为 0600。

最终共 13 次 GET，12 次 200、1 次 404。80 的首页和 `/static/` 下四个直接引用的 CSS/JS 资源、8080 的 `/download/index.html` 和 `/download/static/` 下相同四个文件、以及 80 首页复测，共 11 个响应体与解包文件逐字节一致。详见 `checks.txt`。8080 的 `/` 在原厂配置中没有启用 Web 根目录，串口第 782 行记录 `"/usr/html/index.html" is not found`。`/download` 则指向 `/usr/share/web-data/`，返回 `Content-Type: application/octet-stream` 和 `Content-Disposition: attachment`。Web 兼容性测试应优先使用来宾 80。

## 样本与架构

- `sample.fw` 为 44,336,781 字节 ZIP。运行前后 SHA-256 均为 `65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93`。
- 三个 `.mwf` 分别对应 Magewell Ultra Stream HDMI 1.5.372 的 C、D、E 版。`scripts/unpack.py` 按 MRFS v2 表项提取 `layout.ini`、`mode1.ini`、`mode2.ini`、`uboot`、`itb.normal`，核对每个表项长度和 CRC32，再从 FIT 取 `kernel@1` 和 `ramdisk@1`。三份 XZ 解压后均为 newc CPIO，分别有 2686、2688、2686 项。校验路径后在 `_work/v/{c,d,e}/rootfs` 展开。
- `layout.txt` 包含清单、分区、散列、启动脚本、nginx 配置、工具用法和 `file`、`readelf -h/-A/-d`。C/D/E 的 ELF 段分别从第 8461、8865、9269 行开始，附加设备树信息在第 9692 行，三版对照在第 10132 行。`binwalk.txt` 为原始扫描结果，提取边界以容器表和 FIT 为准。
- 主程序 sbox、sc-control、nginx 及 BusyBox 为 ELF32 小端 ARM EABI5，soft-float ABI，动态解释器 `/lib/ld-linux.so.3`。工具识别为 armel/glibc。三版 sbox、nginx 配置和首页哈希相同，内核、nginx 和 BusyBox 文件哈希存在差异。选择 Rev E 为代表进行运行测试。C、D 仅做了静态核对。

## 四次串行启动

1. **指定工具**（00:14:11–00:15:13）。在 `~/IotAgentQemu` 运行原始 `emu_boot_probe.py`，使用 Rev E rootfs 和 `--probe "GET /"`。`boot.log` 与 `boot.json` 同内容。虽然工具退出码为 0，`outcome=BootFail`、`ok=false`，耗时 62.102 秒。80、443、8080 分别转发至 43303、43937、36995。原文为 `no TCP listener on guest port 80` 和 `ConnectionResetError: [Errno 104] Connection reset by peer`。独立访问转发的 8080 先超时后重置，详见 `helper-8080.txt`。工具识别的守护进程是 nginx，而完整启动后 80 由 sbox 监听，nginx 监听 8080。工具的判据不能代表完整用户空间的启动结果。
2. **原厂内核**（00:15:21–00:15:41）。QEMU 10.2.1，ARM virt、Cortex-A7、512 MiB，使用原始 zImage 与压缩 ramdisk，无网络。20 秒超时退出 124，`vendor-console.log` 确实为 0 字节，`vendor-stderr.log` 只有 timeout 触发的 SIGTERM。详细命令见 `vendor-run.txt`。原厂附加 DTB 指向 HiSilicon Hi3516A，串口为 `uart@20080000`。本机 QEMU 机型清单 `machines.txt` 没有此 SoC，virt 的 PL011 位于 0x09000000。板级地址和设备不匹配是可能原因。无串口输出，无法定位原厂内核具体停止点。
3. **首次通用内核启动**（00:15:41–00:16:31）。详见 `first-virt/`。来宾约 20.90 秒时 8080 已可提供固件网页文件，80 的请求报 `curl: (56) Recv failure: Connection reset by peer`。45.78 秒再次采样时，80、2019、2020 已开始监听。该轮说明固定的早期采样会漏掉服务。
4. **等待实际监听后复测**（00:17:14–00:18:25）。通用内核 `6.1.0-50-armmp`，QEMU ARM virt、Cortex-A15、1 vCPU、512 MiB。将原厂 CPIO 放在最前，附加来宾 `/dev/console`、匹配内核的 virtio 网络与随机数模块和两个观测脚本。`S01lab` 配置回环和 eth0，原厂 udhcpc 随后取得 10.0.2.15。`S99zzobserve` 在原厂 rc5 服务脚本之后采样。保留原始 `/init → /sbin/init → /bin/busybox.nosuid`、inittab、rcS、厂商程序及 Web 配置。网络后端使用 `restrict=on`，HTTP 请求只发往本机转发。检测到 80 监听后再取首页，约 29 秒后重复请求。

## 启动证据和限制

`console.log` 为最终串口原始输出，其中第 191–192 行是 Linux 启动 /init 和 BusyBox 1.27.2，第 281–289 行是 nginx、sbox、rc5 脚本结束和登录提示。第 360 行附近第一次观测到 80 监听，来宾时间 22.48 秒。第 1055 行表明观测完成。`dmesg.log`、`state.txt`、`state-late.txt` 保留内核、挂载、网络和进程详情。设备错误会与串口采样交错。

| 限制 | 关键原文及影响 |
|---|---|
| 数据分区 | 第 200 行 `mount: /data: unknown filesystem type 'jffs2'.`。`/proc/mtd` 只有表头，原厂 fstab 需要 `/dev/mtdblock1`。本次 /data 位于易失的根文件系统上，重启后不能验证持久化。 |
| 媒体驱动 | 第 243–244 行的 mmz 版本为 `4.9.37`，通用内核要求 `6.1.0-50-armmp`。随后 `insmod: can't insert 'mmz.ko': invalid module format`。 |
| 设备依赖 | `export_store: invalid GPIO 111`、`can't create /sys/class/firmware/lattice-ecp3.bit/data: nonexistent directory`、`ifconfig: SIOCGIFFLAGS: No such device`。FPGA、无线网卡和视频采集功能没有得到验证。 |

本轮验证了 HTTP 入口和网页文件的可达性。没有登录、在浏览器执行前端逻辑、上传固件、触发升级、写入闪存或验证重启切换。未执行包内的刷写指令。当前模拟环境可用于复现页面资源请求，不能据此断定升级流程或板级功能兼容。

## 复现与清理

在有该 SSH 配置的终端运行以下命令即可在服务器上重做。约需数分钟，实际取决于服务器负载。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-25/out/commands.sh'
```

`commands.sh` 经 `scripts/scoped.py` 将测试的文件写入限制在本实验目录（允许丢弃输出到 /dev/null）。`scripts/replay.sh` 调用 `extract.sh`、`probe.sh`、`vendor.sh`、`assemble.sh`、`virt.sh` 和 `verify.py`。两轮 ARM virt 的启动器和观察脚本分别保存在 `first-virt/` 与 `scripts/`。复跑沿用服务器的 iotverify 环境、QEMU、Go、`~/datasets/kernels/arm_virt` 和 `~/IotAgentQemu`，以只读方式使用外部代码与内核。结果写入新的 `out/replay-XXXXXXXX/`，转发端口动态分配，退出时删除本轮 `_work/`。

本次分步执行并校验了各阶段，整理后的总入口做了语法检查。`validation.txt` 记录文件列表、响应和日志的一致性检查。`pgrep.txt`、`cleanup.txt` 记录各轮间及结束时的 `pgrep -a qemu-system` 检查，对无关任务仅保留 PID 和程序名。本实验各轮未并行，未干预其他任务。最终 QEMU 已回收，`_work/` 已删除，样本哈希复核通过。
