# PLANEX SZXG-0008IM-HC 1.1.0.25 固件仿真记录

**结论为部分启动。** 大端 MIPS Malta 虚拟机运行了固件的 BusyBox `init`、`/etc/rc`、`bootklogd` 和 `initd`。固件没有自行完成初始化。手动启动固件自带的 `/bin/boa -c /home/` 后，HTTP 首页和登录页均可读取，正文与解包文件逐字节一致。可据此验证两个静态页面的交付。未执行登录、上传、写入闪存、固件升级或浏览器端脚本，动态接口和升级流程仍未验证。

2026-12-28 在 `ssh -o BatchMode=yes Tsinghua` 连接的 `manakaao` 上运行。时间以服务器日志的 UTC+08:00 为准，HTTP 日期使用 GMT。目录为 `~/lab_runs/B15-06/`，文中相对链接以 `out/` 为起点。所有端口均为测试期间的临时映射。

## 关键结果

| 阶段 | 来宾及宿主端口 | 实测结果 |
| --- | --- | --- |
| [指定工具](boot.json) | 192.168.0.1:80 ← 127.0.0.1:57191 | `BootFail`，41.631 秒，未监听，`GET /` 连接重置 |
| [malta-04](malta-04/run.txt) | 10.0.2.15:80 ← 127.0.0.1:42777 | 自动阶段连接重置。手动启动 Boa 后 `GET /` 返回 200，225 字节 |
| [malta-05](malta-05/run.txt) 自动阶段 | 10.0.2.15:80 ← 127.0.0.1:48325 | 来宾时间 51.53 秒时无 TCP/UDP 监听，curl 退出码 56 |
| malta-05 手动阶段 | 同上，来宾 `:::80`，PID 13499 | [GET /](malta-05/manual.http) 返回 200，225 字节。[GET /login.html](malta-05/login.http) 返回 200，9,885 字节 |
| malta-05 复测 | 同上 | 约 10 秒后[再次 GET /](malta-05/repeat.http) 仍返回 200，225 字节 |

`Server: Hydra/0.1.8` 与来宾的 Boa 启动日志一致。首页由 JavaScript 设置 `window.location.href` 跳到 `login.html?ver=…`，HTTP 层返回 200。登录页通过独立 GET 读取。三次成功响应正文的比对及 SHA-256 见 [http-checks.json](http-checks.json)。`eth0` 为 10.0.2.15/24，`lo` 为 127.0.0.1。`netstat` 显示通配 IPv6 监听，同时从 IPv4 转发访问成功。最终采样只见 TCP 80，无其他 TCP/UDP 监听。指定工具还建立了 `56889 → 443` 和 `55353 → 8080` 的宿主映射，不能据此认定来宾服务存在。手工仿真使用 `restrict=on`，仅在宿主回环地址转发 80。

## 固件布局

- `sample.fw` 为 9,350,298 字节的 ZIP，原始校验值见 [sample.sha256](sample.sha256)。7z 解出 `SZXG-0008IM-HC_v11025/SZXG0008IMHC_v11025.bix`，大小 9,336,447 字节。BIX 头长 64 字节，载入地址 `0x80000000`，入口 `0x80332D60`，版本 `1.1.0.25`。
- 从 BIX 偏移 `0x40` 解 LZMA 得 12,353,544 字节，包含厂商 Linux 3.18.24。其偏移 `0x4872d8` 是 gzip，解出 9,050,624 字节的 newc CPIO。宿主提取时跳过 `dev/*`，原始设备节点清单在 [initramfs-list.txt](initramfs-list.txt)。自建来宾保留原 CPIO 及设备节点。
- `sqfs.img` 和 `modsqfs.img` 均为 SquashFS 4.0/XZ，分别解到 `_work/rootfs/sqfs` 和 `_work/rootfs/modsqfs`。`/bin/boa → /sqfs/bin/boa`，`/home/web → /sqfs/home/web`。厂商 rc 将 `web_org` 复制到 `/webtmp/web` 后，首页和登录页符号链接才有目标。
- BusyBox、initd、Boa 等为 ELF32 MSB，MIPS32r2、o32 ABI，解释器 `/lib/ld-uClibc.so.0`。`readelf` 的 Machine 字段显示 MIPS R3000，具体指令集见 Flags。完整文件列表和程序头在 [layout.txt](layout.txt)。工具、内核与模块版本、校验值、启动脚本原文见 [environment.txt](environment.txt)。

## 启动过程与失败证据

1. **指定工具。** 在 `~/IotAgentQemu` 运行 [harness.sh](scripts/harness.sh)，只传入 `--probe "GET /"`。识别结果为 `mipseb`、`uClibc`、`/bin/boa`。工具进程退出码为 0，JSON 内 `ok=false`。原文为 `no TCP listener on guest port 80` 和 `ConnectionResetError: [Errno 104] Connection reset by peer`。见 [boot.log](boot.log)、[harness-status.txt](harness-status.txt) 和 [QEMU 命令](harness-qemu.txt)。工具自行关闭临时 VM，串口记录来自后续自建 VM。
2. **[malta-01](malta-01/console.log) 与 [malta-02](malta-02/console.log)。** 将两棵 SquashFS 目录直接放入 initramfs，先用脚本作为 rdinit，再尝试原 `/init` 加一条 sysinit。两次均反复输出 `[SHM] shm open fail error=Invalid argument`。32 秒内未见预期采样结束标志，未能确认具体报错进程。
3. **[malta-03](malta-03/console.log)。** 改用静态大端 MIPS Go 启动辅助程序，加载 Malta 的 `mii.ko` 与 `pcnet32.ko`，启动独立采集进程，PID 1 随即 exec 固件原 `/init`。固件挂好 proc 后再绑定展开目录。第 206–212、262–268 行记录了 `mount -o loop /sqfs.img /sqfs` 等待 `block-major-7` 的模块加载。尝试 `/bin/boa -c /etc -d` 时出现 `/bin/boa: option requires an argument -- d`。随后依据固件 `handler` 中的 `boa -c /home/ %s &` 调整参数。
4. **[malta-04](malta-04/console.log) 与 [malta-05](console.log)。** 仅在来宾 RAM 中将两个 .img 移到 `/lab/`，让原脚本的 loop 挂载快速返回。采集程序将预先展开的目录绑定到 `/sqfs` 和 `/modsqfs`。原 `/init`、`/etc/inittab`、`/etc/rc`、Boa 可执行文件及 Web 文件保持原样。串口中两个 `No such file or directory` 来自移动镜像，实际目录由 bind 提供。第 158–181 行可见 `/dev/mtdblock3`、`4`、`7` 用于配置、日志及 OEM 的 JFFS2 挂载均报 `No such device`。部分厂商日志同时带有 `RTK_INIT_FAILURE` 和 `OK`，以 mount 错误与 `/proc/mounts` 为准。
5. **硬件依赖。** [console.log](console.log) 第 182–242 行有 27 次 `invalid module format`，包括 `rtcore`、`rtk`、`rtdrv`、`defdb`。`defdb: disagrees about version of symbol module_layout` 与模块 `vermagic=3.18.24`、来宾内核 `4.19.0-21-4kc-malta` 不匹配相符。第 458–511 行，`/etc/rc` 在等待第 102 行的 `initd`，后面的 `inetd`、`polld`、`timed` 未见启动。第 571 行可见 `modprobe -q -- char-major-126`，另一次采样有 `char-major-126-0`，对应原 CPIO 中 `/dev/defdb` 的 126:0。结合 `initd` 多次处于 `call_usermodehelper_exec`，推测它在等待缺失的厂商设备。尚不能确定这是唯一依赖。第 512 行起是显式启动 Boa，至 69.87 秒时 `/var/system_ready` 仍不存在。
6. **原厂内核补测。** 此版 `qemu-system-mips` 列出 `malta` 和 `none`，未列出 Realtek 交换机板型。把解压原始载荷按 BIX 地址封入单段 ELF，载荷逐字节不变。[QEMU 报错](original/qemu.stderr) 为 `Some ROM regions are overlapping`，内核段覆盖 Malta PROM 的 `0x2000–0x3040` 区间。随后用 [generic loader](original-direct/run.txt) 直接加载原始载荷并设置入口，18 秒内串口为 0 字节，未确认内核启动。此方式没有模拟 Realtek 外设或提供原板引导参数，空串口不足以判定固件本身损坏。

## 复现与原始记录

在 SSH 客户端执行以下任一命令。默认串行重放全部尝试，`--web` 只做解包、指定工具和最后的长时间观察。每轮使用新的 `out/replay-*`，不会覆盖此处首轮日志。脚本要求 `_work` 不存在，结束自动清理本次工作目录。宿主端口、进程号与采样时间会变化。

~~~sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-06/out/commands.sh --web'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-06/out/commands.sh'
~~~

- [commands.sh](commands.sh) 调用 [scripts/](scripts/) 中的脚本。[guest.go](scripts/guest.go) 负责网卡、目录、采样和手工启动 Boa，[run-vm.py](scripts/run-vm.py) 串行管理虚拟机、curl 和退出。
- [console.log](console.log) 是 malta-05 逐字节串口副本。[netstat.txt](netstat.txt) 汇集来宾 `netstat -lntup`、`/proc/net/*` 和宿主按端口过滤的 `ss -lntp`。未监听阶段 netstat 的进程提示由 `/proc/net` 空表交叉核实。
- [probes.txt](probes.txt) 按轮次汇总。每个 `malta-*` 子目录的 `run.txt` 保存启动命令及时间，`console.log`、`qemu.stderr`、`*.ss`、`*.curl`、`*.http` 分别保留原始串口、QEMU 错误流、宿主监听、curl 详细输出和 HTTP 响应头及正文。失败请求的 `.http` 为空，错误见 `.curl`。

## 独立复跑和清理

首轮 VM 均退出且移除首轮工作目录后，实际执行了 `bash out/commands.sh --web`，脚本退出码 0。复跑从同一个 ZIP 重新解包，[文件清单](replay-20261228-182928-2675068/layout.txt) 与首轮完全一致。指定工具再次返回 [BootFail](replay-20261228-182928-2675068/boot.json)，端口 37735。随后独立构建的 Malta 来宾在 52.59 秒仍等待 initd，手动启动后 Boa 的 PID 为 11281。通过 `127.0.0.1:46069 → 10.0.2.15:80` 请求首页、登录页和再次请求首页，全部返回 200，三次[响应正文比对](replay-20261228-182928-2675068/http-checks.json) 均通过。来宾时间 70.97 秒时仍见 `initd` 等待。见 [复跑串口](replay-20261228-182928-2675068/console.log) 和 [命令及时间](replay-20261228-182928-2675068/malta-05/run.txt)。

本任务每次只启动一台虚拟机，未操作同机其他任务的进程。所有自建 VM 均由启动它的父进程回收。最后执行 `pgrep -a qemu-system` 及 `ss -lntp`，本任务残留 VM 为 0，所用转发端口均已释放。`_work/` 已删除，`sample.fw` 通过首轮 SHA-256 复核。见 [cleanup.txt](cleanup.txt) 和 [复跑清理记录](replay-20261228-182928-2675068/cleanup.txt)。
