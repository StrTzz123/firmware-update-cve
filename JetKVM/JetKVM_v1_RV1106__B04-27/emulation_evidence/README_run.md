# B04-27 固件启动记录

在 Tsinghua 上于 2026-12-29 00:19–00:26（服务器时间 UTC+8）执行。目录为 `~/lab_runs/B04-27/`。下文文件路径相对 `out/`。

**结论**　JetKVM v2 系统版本 0.2.8。使用通用 ARM 内核可以启动固件原有的 BusyBox init，完成系统盘扩容、挂载独立数据盘、进入串口 shell 并通过 DHCP 获取地址。应用启动时缺少 `/userdata/jetkvm/bin/jetkvm_app`。两轮通用内核实验均未观测到 TCP 或 UDP 监听，HTTP 根路径无响应报文。原厂内核未取得可判读的启动日志。未验证 Web 界面、升级 API、A/B 切换或写盘升级。

## 实验结果

| 步骤 | 证据 | 结果 |
| --- | --- | --- |
| 指定工具 | `boot.log`、`boot.json`、`boot.exit` | armhf、uClibc、bus_mode 为 none。返回 NoWebDaemon，退出码 1。未创建 VM，未分配 host_port，也未发 HTTP。 |
| 原厂 Linux 5.10.160 | `vendor.status`、`vendor.console.log`、`vendor.stderr` | 从 FIT 取出原厂 zImage，在 virt / Cortex-A7、QEMU 生成的设备树、无网卡下直接引导。15 秒内串口 0 字节，timeout 返回 124。 |
| 通用内核和内存根文件系统 | `ram/` | 启动至 shell。缺少 eMMC 设备，挂载 userdata 失败。DHCP 成功。127.0.0.1:52673 转发至 10.0.2.15:80，curl 退出 56。 |
| 通用内核和两块 ext4 盘 | `disk/`、`console.log` | 启动至 shell，两个文件系统均挂载为可读写。127.0.0.1:41759 转发至 10.0.2.15:80，curl 退出 56。串口记录关机，QEMU 退出 0。 |

`emu_boot_probe.py` 在 NoWebDaemon 分支打印 JSON 后提前退出，未执行写入 `--json` 的代码。已验证标准输出是有效 JSON，并把 `boot.log` 原样复制到 `boot.json`，见 `boot.source`。自建 VM 的端口、时间和请求结果单列在 `result.json` 中。

## 样本和启动路径

- `sample.fw` 为 GNU tar，含 `uboot.img`、`boot.img`、`system.img` 三项。没有独立的 userdata 镜像。前两项为 FIT，后者为 ext4。用 tar 定向提取，debugfs 只读 rdump 到 `_work/rootfs`。文件清单、主程序的 file、readelf -h 和 -A、镜像散列、原始目录查验见 `layout.txt`。解包时普通账号无法恢复部分属主，`unpack.log` 中 738 条更改属主的警告已保留。内存启动的 cpio 统一按 0:0 打包，磁盘启动使用 ext4 镜像副本，保留了原有属主。
- BusyBox、rk_ota 等为 ARMv7-A 小端 ELF32、EABI5 硬浮点，动态解释器 `/lib/ld-uClibc.so.0`。应用文件缺失，无法单独判断该程序的架构。`fit.txt` 记录 FIT 各段的偏移、大小及 SHA-256 与内置 hash 的比较，未验证签名。原厂内核版本见 `vendor.kernel.txt`。
- 设备树标识为 JetKVM，compatible 含 `rockchip,rv1103g-38x38-ipc-v10` 和 `rockchip,rv1106`。原始启动参数指定 ttyFIQ0 和 0xff4c0000 的 8250 串口。QEMU 10.2.1 的机型清单中没有对应板型，virt 使用 0x09000000 的 PL011。原厂内核无输出可能与板级设备和串口差异有关，无法定位最后执行位置。没有启动原厂 U-Boot。
- 替代内核来自服务器 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，QEMU virt、Cortex-A15、TCG、1 核、512 MiB。用随内核提供的 virtio-mmio、网卡等模块。`CONFIG_EXT4_FS=m`，服务器该目录缺少 ext4 模块。通过 HTTPS 将 Debian 的 `linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb` 下载至临时目录，仅提取所需文件。包内内核和 virtio_mmio.ko 分别与现有文件逐字节相同。来源、散列、模块依赖见 `deb.log`。宿主机未安装软件包，也未挂载样本。
- 磁盘实验将 system.img 副本补至 64 MiB，另建 64 MiB 空白 ext4 数据盘。引导脚本 `disk-preinit` 按 virtio 序列号识别磁盘，在来宾内用符号链接将 mmcblk0p8、mmcblk0p10 对应到 vdb、vda，随后 switch_root 到原系统并执行原始 `/init`。其余 eMMC 分区未提供。只对临时盘发生写入，`storage-check.txt` 和 `volumes.log` 记录前后状态。
- 原始启动链为 `/init → /sbin/init → /etc/inittab → rcS → S20linkmount → S21appinit → RkLunch.sh`，关键脚本见 `boot-scripts.txt`。系统盘由原脚本从 12137 个 4 KiB 块扩至 16384 个块。启动日志第 211–228 行显示切换根目录、在线扩容、检查和挂载数据盘成功。

## 应用和服务

`console.log` 第 271–272 行保留了应用启动失败的原文。

```text
chmod: /userdata/jetkvm/bin/jetkvm_app: No such file or directory
/oem/usr/bin/RkLunch.sh: line 126: can't create /userdata/jetkvm/last.log: nonexistent directory
```

原始 system.img 的 `/userdata` 和 `/var/www` 均为空。RkLunch.sh 会检查 `/userdata/jetkvm/jetkvm_app.update`，然后尝试启动上述应用。样本内两个文件均未找到。第二次成功挂载独立数据盘后仍然报同样的错误，关机后盘内仅见 lost+found 和 .mac_address。继续验证 Web 需要配套的应用和数据内容。包中含有 `/usr/bin/rk_ota`，本次没有调用它。未补入第三方应用、开启开发模式或替代 Web 服务。

另有 12 次厂商驱动加载失败。内核报告模块版本为 5.10.160，当前为 6.1.0-50-armmp，报 `invalid module format`。还出现缺少 I²C 设备、Rockchip 媒体节点和 PCI 主桥资源冲突的日志。virtio-mmio 网络和磁盘已正常工作。硬件相关功能及应用补齐后的表现仍待验证。

- 来宾进程可见 PID 1 init、串口 shell 和 udhcpc，未见 jetkvm_app 或 Dropbear。eth0 获得 10.0.2.15/24，lo 为 127.0.0.1。udhcpc 是 DHCP 客户端。
- QEMU 使用受限用户网络 `restrict=on`，仅将一个宿主机回环端口转发到来宾 TCP 80。请求前后 `netstat -lntu` 均只有表头，`/proc/net/{tcp,tcp6,udp,udp6}` 也无条目。41759 和 52673 是临时宿主转发端口，关机后已释放。
- 仅请求 `GET /`。curl 与回环转发端口建立连接后收到 `curl: (56) Recv failure: Connection reset by peer`。没有 HTTP 状态行、响应头或响应体，未观察到可用的 Web 或升级接口。

## 查阅和复现

`console.log` 是磁盘轮完整串口字节流，含来宾命令回显和末尾的 dmesg。日志末段重复的内核行来自 dmesg。按行号提取的关键事件在 `disk-events.txt`。顶层 `probes.txt` 保留 curl 合并输出，`netstat*.txt`、`sockets.txt`、`ps*.txt`、`mounts.txt`、`network.txt`、`identity.txt`、`modules.txt`、`dmesg.log` 均为磁盘轮原样副本。`ram/` 和 `disk/` 分别保存各自的命令行、串口输入、日志及结果。

在可访问 Tsinghua 的终端可用下列第一条命令离线核验已存日志。第二条命令重新执行，会覆盖本次日志，临时端口和时间将变化。重跑依赖同一服务器环境及 Debian 软件包可下载。复现脚本包括校验与清理，README 记录的是首次结果。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-27 && ~/.conda/envs/iotverify/bin/python -B out/check.py | cmp - out/result.json'
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B04-27 && bash out/commands.sh'
```

三次自建 VM 顺次执行。原厂内核试验由 timeout 结束，另外两次均在同步后关机。用 `pgrep -a qemu-system` 核对，未留下本次 VM。其他任务的进程未干预，保存时省略其参数。见 `qemu.before.txt`、`qemu.after.txt`、`cleanup.txt`。已删除 `_work/`，原始样本 SHA-256 与开始时一致。

