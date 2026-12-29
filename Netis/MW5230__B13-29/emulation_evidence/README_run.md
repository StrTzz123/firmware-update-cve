# B13-29 固件 QEMU 仿真记录

2026-12-28，清华 Linux 服务器，时间采用服务器时区 UTC+8。工作目录为 `~/lab_runs/B13-29`。所有运行均通过 `ssh -o BatchMode=yes Tsinghua` 发起。

## 结论

**已在 QEMU 全系统仿真中运行到原厂 `init.sh` 结束，Web 页面可访问。** 采用 Debian Malta 内核、内存中的 Flash 配置文件和虚拟以太网。最终由固件 `/sbin/init` 作为 PID 1 拉起原厂服务。保留了原始程序和配置脚本。启动使用固件生成的默认配置，无法代表某台设备的实际出厂参数。

最终结果在 `bridged/`。本次运行从 19:06:41 到 19:07:40。串口 `console.log` 第 202–205 行记录配置初始化返回 0 和原厂 init 启动，第 995 行显示网桥开始转发，第 1087 行显示 `END init.sh`。首次 HTTP 探测在 19:07:20，20 秒后再次 GET 根路径，均成功。只验证了页面响应和原文件一致性，未执行浏览器交互、登录、动态 CGI 流程、固件上传、校验、写 Flash 或升级后重启。

**仍有硬件限制。** 第 222 行仍报告缺少 `/dev/mtdblock1`，串口还记录了无线接口、GPIO、USB 及旧内核参数相关错误。第 1055 行记录 `SIGSEGV to reload`，此时来宾约运行 27.6 秒。后续 PID 1、网络服务及 HTTP 仍正常响应。不能据此判断实体按键、无线、WAN 或持久化功能可用。没有测试原始内核在原板上的行为。

## 最终网络与服务

本次宿主 `127.0.0.1:52831` 转发到来宾 `192.168.1.1:80/tcp`。宿主 `ss.txt` 对应 QEMU PID 3200984。来宾 `br0` 为 192.168.1.1/24，成员为 `eth0`。另有模拟 WAN 的 dummy 接口 `eth1` 和 `lo`。只转发 Web 端口，仿真结束后已关闭。

来宾启动约 36.37 秒及 55.46 秒时，两次快照一致。下表按 `netstat -lntu`、`/proc/net/{tcp,udp}` 及进程 fd 中的 socket inode 核对，明细在 `listeners.tsv`。除 HTTP 外，只记录套接字和进程，未测试协议功能。UDP 行表示绑定地址。高位端口可能随启动变化。

| 进程 | 来宾 PID | TCP | UDP | socket inode |
| --- | ---: | --- | --- | --- |
| Boa HTTP | 301 | 80 | — | 7843 |
| dnrd | 564 | 53 | 53 | 8296、8295 |
| udhcpd | 1591 | — | 67 | 8886 |
| miniigd | 1643 | 52869 | 1900、57388 | 9016、9017、9018 |
| cdrom_wizard | 241 | — | 20010 | 7718 |

其中 UDP 57388 绑定于 `192.168.1.1`，其余为 `0.0.0.0`。最早一次采样只见 TCP 80 和 UDP 20010，网络重配完成后才观察到其余端口。

## HTTP 结果

| 请求 | 返回 | gzip 正文大小 | 与固件逐字节比对 | 原始 curl 输出 |
| --- | --- | ---: | --- | --- |
| `GET /` | HTTP/1.1 200 OK | 6593 B | `/web/welcome.htm` | `bridged/root.http` |
| `GET /index.htm` | HTTP/1.1 200 OK | 1182 B | `/web/index.htm` | `bridged/index.http` |
| `GET /update.htm` | HTTP/1.1 200 OK | 614 B | `/web/update.htm` | `bridged/update.http` |
| 再次 `GET /` | HTTP/1.1 200 OK | 6593 B | `/web/welcome.htm` | `bridged/repeat.http` |

响应头为 `Server: Boa/0.94.14rc21`、`Content-Type: text/html`、`Content-encoding: gzip`。请求使用 `Host: 192.168.1.1`，未跟随跳转。根路径实际返回欢迎页，和 `/etc/boa.conf` 中声明的 `DirectoryIndex index.htm` 有区别。每个 `.http` 都保留状态行、CRLF、完整响应头和原始压缩正文。对应 `.cmd`、`.stderr` 和 `result.json` 保存命令、标准错误和退出码。逐项哈希及匹配结果见 `http-summary.txt` 与 `summary.json`。

## 启动过程与失败位置

1. 读取 `emu_boot_probe.py` 和帮助文本，核对样本 SHA-256。Binwalk 在 0x2818 识别出 LZMA 数据，在 0x15FC62（1440866）识别出 SquashFS 4.0，gzip 压缩，8891732 字节，906 个 inode。文件系统为小端，主程序为 32 位大端 MIPS-I，o32 ABI，解释器为 `/lib/ld-uClibc.so.0`。据 ELF 选择 `qemu-system-mips`。
2. 非特权 `unsquashfs` 返回 2，创建了 720 个文件、25 个目录和 120 个符号链接。41 个设备节点在宿主无法创建，原文保留于 `unpack.log`。完整清单由 `unsquashfs -lln` 直接读取镜像，见 `layout.txt`，包括 `/dev/mtd`（块设备 31,0）。来宾使用 devtmpfs，单有设备节点也无法提供原板的非易失配置。
3. 在 `~/IotAgentQemu` 运行原工具和 `--probe "GET /"`，退出 1。见 `boot.log` 中的 `ValueError: Vendor mountpoint is not a directory: /sys`。原固件 `/sys -> /var/sys`。工具在序列化前抛出异常，未给出 outcome、host_port 或 HTTP 结果。顶层 `boot.json` 为 `collect.py` 依据错误日志补记的失败记录，空值没有推测填充。
4. 仅在第二份副本上将 `/sys` 链接换成目录，重跑工具。内核启动约 3.49 秒后，执行 `/init` 的 BusyBox 出现 `SIGSEGV`，随后 kernel panic。见 `retry.log` 第 34–38 行，工具再次退出 1。该错误发生在工具的初始化环境中。
5. 改用自建 initramfs，保留固件 `/sys`、`/tmp` 的原链接及原厂可执行文件。独立静态 BusyBox 负责挂载 proc、devtmpfs、sysfs、devpts，加载 mii 和 pcnet32，设置网络。随后 `exec /sbin/init` 将 PID 1 交给固件。在 `native/console.log` 第 165 行可见 BusyBox v1.00-pre8 已启动。第 166 行提示缺少 `/etc/init.d/rcS`，仍进入 msh 和 `/etc/profile`。第 173–204 行出现 `/proc/led_gpio: cannot create`、`ERROR: open /dev/mtd failed, No such file or directory.`、`Error: can't read default config from flash`、`The system is going down NOW !!`。来宾终止其他进程，未到达 Web 探测点，宿主到 65 秒上限后回收。此轮仅分配转发端口 38563，不能据此判断服务已启动。
6. `web/` 与 `verified/` 在同样的系统仿真中用简化的 PID 1，按固件 `/bin/webs` 的参数直接运行 `/bin/boa -p /web -f /etc/boa.conf`。原厂页面、配置及 Boa 二进制保持原样，未执行完整配置生成流程。串口保留 `htauth.c:user_auth:236;get password error!`，因此只确认已读取的页面。首次 47697 端口的 GET 成功，但静态 BusyBox 的 netstat 不支持 `-p`。第二次单独启动使用 `netstat -lntu` 并比对 socket inode。单独运行 Boa 的两轮中都有认证配置读取错误，最终网桥方案里未见同一错误。
7. `factory/` 在来宾 devtmpfs 下创建 16 MiB 的全零普通文件 `/dev/mtd`，运行固件 `/bin/flash default`。起初配置头无效，随后程序生成默认设置并返回 0。这是易失的文件替代，容量为实验选择，不涉及宿主磁盘或真实 MTD。固件继续拉起服务，但出现 `br_add_bridge: Package not installed` 及 `bridge br0 doesn't exist!`。固件重配后 eth0 失去 IPv4 地址。原转发 52865 两次 GET 都是 curl 28 超时，接收 0 字节，见 `factory/*.stderr`。
8. `bridged/` 保持上述初始化，按固件默认 LAN 地址 192.168.1.1 配置 QEMU 子网。额外加载 llc、stp、bridge、dummy 和基本 iptables 模块，将 dummy0 改名为 eth1，等待原厂脚本完成建桥。已观察到 `br0: port 1(eth0) entered forwarding state` 及上表所列服务。本次只有这一方案同时核实了原厂启动脚本结束、网络重配及 HTTP 正文。配置初始化和设备节点都位于来宾 RAM，未写回样本。

## 从空工作目录复跑

删除首次运行的 `_work/` 后，实际执行了 `bash out/commands.sh bridged`，退出码为 0。日志在 `replay.log` 和 `replay.SZOrqnNf/`，本次回环端口为 57539。再次出现 `END init.sh`，四次 GET 均为 200，压缩正文逐字节一致。监听进程及端口与上表吻合，唯有 miniigd 绑定在 192.168.1.1 的 UDP 端口由 57388 变为 35335。两次均观察到 `reload` 段错误。复跑脚本也已清理临时目录，校验结果在该目录的 `checks.txt` 和 `sample.after.txt`。

## 环境、复现和清理

- `environment.txt` 记录 QEMU、Python、Go、curl、工具、内核、模块和原始文件哈希。`layout.txt` 为归档清单和 ELF 头，`startup.txt` 为启动脚本的行号和相关链接。`help.txt` 为工具帮助。
- 自建启动使用 QEMU 10.2.1，Malta、24Kf、256 MiB，Debian `vmlinux-4.19.0-21-4kc-malta`，未加载样本自带内核。未仿真原板 SoC、无线设备或真实 Flash 控制器。`pack.py` 调用服务器现有工具的 newc 写入器。辅助 BusyBox 来自 [Debian Buster mips 静态包](https://archive.debian.org/debian/pool/main/b/busybox/busybox-static_1.30.1-4_mips.deb)，只解到临时目录，校验值对照了 Debian 包索引（`busybox.package.txt`）。固件自己的 BusyBox 保留在 `/bin/busybox`。网桥等模块取自 [Debian 同版本内核包](https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb)，校验值见 `kernel.package.txt`。已用 cmp 确认包内 vmlinux 和服务器提供的内核完全一致。两个包均未安装到宿主。
- `init.sh` 为来宾准备环境。`run.py` 在宿主启动单台 QEMU，使用 `restrict=on`、单个回环转发、无宿主磁盘映射。每次的 `qemu.cmd` 保存实际参数。`console.log` 为串口原始字节流，含内核、用户空间、进程、网卡和套接字。`netstat.txt` 是其中的原文片段。`ss.txt` 只查本次转发端口。`probes.txt` 是复核首个 GET 的原样输出，正文包含二进制 gzip 数据。顶层四个文件都取自 `bridged/`。
- `native/`、`web/`、`verified/`、`factory/`、`bridged/` 分别保存各次尝试。在探测点前关机的轮次无 HTTP 记录，空监听快照表示未采到。宿主主动回收 VM 时出现的 signal 15 见 `qemu.stderr.log`，QEMU 进程返回码不能代表固件启动成功。`collect.py` 整理汇总，`audit.py` 在清理前校验响应、监听与文件，结果见 `checks.txt`。
- `commands.sh` 默认依次复现原工具、修正挂载点的副本及五次自建启动。建议从 SSH 客户端直接复现最后一轮，使用 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-29/out/commands.sh bridged'`。将参数改为 `web` 会只运行独立的 Boa 验证。需保留现有内核、模块、IotAgentQemu 代码与 Python 环境，并能下载所需的 Debian 包。重跑结果进入新建的 `out/replay.*`，端口、PID 和时间会变化。脚本在已有 `_work` 时停止，避免覆盖。
- 本任务的虚拟机依次运行，启动前检查 `pgrep -a qemu-system`，仅回收本任务启动的子进程。共享服务器上有其他任务独立启动 QEMU，可能出现在中途快照中。最终检查见 `qemu.final.txt` 和 `cleanup.txt`。已清理本任务的 `_work/`，`sample.fw` 前后 SHA-256 一致。
