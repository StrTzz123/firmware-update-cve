# B08-25 · Panabit 全系统仿真记录

**已安装到虚拟盘并经 GRUB 正常启动，管理登录页可读。** 使用固件自带的 Linux 5.4.119、SysV init、Panabit 启动脚本和服务程序。两轮使用 e1000e 管理口的实测均得到 HTTPS 302 → 200。测试止于公开登录页和一张页面图片，未登录、提交表单、执行升级或验证数据转发性能。

## 实验范围与复现

- 实验在 `ssh -o BatchMode=yes Tsinghua` 连接的 Linux 服务器上完成，目录为 `~/lab_runs/B08-25/`。事件时间使用 UTC，服务器和来宾机的部分记录使用 UTC+8。首轮安装于 2026-12-28 19:15:51 UTC 启动。
- `sample.fw` 为 48,234,496 字节的 ISO 9660 安装盘。SHA-256 为 `d3094c11ba8fcae768f1ae948359a35189632ba0283dab1d6aa7706fec0e3247`。环境版本、内核和应用摘要见 `environment.txt`。
- `commands.sh` 将实测步骤整理为重放脚本。保留同目录的 Python 和 shell 辅助脚本。在原服务器执行下列命令即可从样本重建临时盘。输出使用新的 run 前缀，原记录保留。重放需要 KVM、可用内存和磁盘空间，约需数分钟。只在不存在 `_work/` 时创建工作区，结束后清理。首次记录来自分步执行，整理后的脚本做过语法检查。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-25/out/commands.sh'
```

每轮的 `qemu.cmd` 保留实际启动参数，`events.log` 记录 PID、输入或退出时间，`qemu.stderr` 保留 QEMU 原始诊断。各轮串行运行，专用名称为 `B08-25-compat`。安装器只看见在本任务目录内新建的 8 GiB 稀疏虚拟 SATA 盘。没有传入物理块设备。

## 素材与启动链

1. 7z 识别到 ISO 末尾有 616,448 字节尾部数据，提示 `There are data after the end of archive`，随后输出 `Everything is Ok`。保留原件。ISO 中的 `images/initrd.img` 是 XZ 压缩的 newc cpio，解压后 339,434,496 字节。宿主机展开普通文件时跳过了 dev 下三个字符设备节点，启动镜像仍保留原节点。
2. 安装环境的 `/init` 启动 `/sbin/init`，默认运行级别 3，`/etc/rc.local` 调用 `/sbin/xinstall`。应用位于 `/root/panabit.tgz` 的 `PanabitFREE_TANGr7p5_20250827_Linux3/`。init、bash、panaos 和 ipe_httpd 均为小端 ELF64 x86-64，动态加载器为 `/lib64/ld-linux-x86-64.so.2`。见 `layout.txt` 的 ISO 清单、file、readelf -h 及三份归档清单。
3. 按要求在 `~/IotAgentQemu` 运行 `emu_boot_probe.py`，根目录指向安装环境 `_work/rootfs`，参数为 `--probe "GET /"`。返回码 1，结果为 `UnsupportedArch`，未产生 host_port 或 HTTP 响应。该工具的后端支持 mipsel、mipseb、armel 和 armhf。提前退出时仅打印 JSON，因此验证后把 `boot.log` 逐字节复制为 `boot.json`，未覆盖原始结果。后续改用 qemu-system-x86_64 10.2.1、Q35、KVM、4 vCPU、4096 MiB 内存。
4. `make-initrd.sh` 在工作区的安装 initrd 副本之后追加一个 newc 归档，只增加 `/etc/rc.d/rc3.d/S98observe`。该脚本由安装器随系统复制到临时盘，使用 ttyS2 导出 dmesg、进程、挂载、配置加载状态、ip、netstat、ss 及控制台快照。保留厂商 init、rc.local、ipectrl 和应用二进制。安装后由 rc.local 调用 `/usr/panabit/bin/ipectrl start`。
5. 安装器按默认值配置管理口。四个 XFS 分区分别挂载到 `/`、`/usr/panabit`、`/usr/panaetc`、`/usr/panalog`。安装结束时四个分区均已卸载。安装环境重启阶段另报 `umount: /: not mounted.`，见 `install1/console.log`。后续从盘启动确认四个文件系统均可读写挂载。

## 各轮结果

| 目录 | 启动方式 | 服务器回环端口 → 来宾端口 | 结果 |
| --- | --- | --- | --- |
| install1 | 安装内核和安装 initrd，e1000 + igb | 无 | 完成分区、安装 GRUB、配置管理口，自动重启，QEMU 按 -no-reboot 退出 |
| disk1 | GRUB，e1000 + igb | 33361 → 80，46661 → 443 | cfgload=1，443 已监听。eth0 反复报 `TX DMA map failed`，HTTP 和 HTTPS 均超时，curl 28 |
| disk2 | 双 igb | 无可用转发 | QEMU 设备创建阶段退出 1，`PCI: slot 20 function 0 not available for igbvf, in use by igbvf,id=(null)` |
| disk3 | 仅挂虚拟盘，由 GRUB 启动，e1000e + igb | 33681 → 80，34949 → 443 | 登录提示、cfgload=1、HTTPS 登录页和图片均已确认 |
| serial1 | 直接加载已安装系统所用内核和 /boot/initrd.img-5.4.119，使用同一虚拟盘 | 36069 → 80，37245 → 443 | 连续记录串口，从内核、应用就绪到登录提示，复现相同 Web 结果 |

disk1 退出后首次切换时锁尚未释放，启动器拒绝并发，错误见 `launcher-retry.log`。等待上轮进程回收后改用阻塞式互斥锁。disk3 沿用相同 MAC 和 PCI 位置，只将管理网卡从 e1000 改为 e1000e，未再出现发送 DMA 报错。未进一步定位驱动内因。

disk3 的原厂 GRUB 使用 VGA，ttyS0 仅有登录提示。该轮 `ttyS2.log` 含 BOOT_IMAGE、GRUB 配置、分区、内核与服务状态。serial1 复用 GRUB 的 root UUID 和其余启动选项，补加 `console=tty0 console=ttyS0,9600n8 loglevel=7 panic=-1`。ISO 与 /boot 的 vmlinuz 经 cmp 确认相同。顶层 `console.log` 为 serial1 的 ttyS0 原文。每轮 `ttyS2.log` 中 SysV 的 boot.log 会累积历史引导记录，可按时间及 SNAPSHOT 分段辨认。

## 网络和 HTTP 实测

- eth0 为管理口，地址 `192.168.0.200/24`，网关 `192.168.0.1`。eth1 为数据口，PCI 地址 `0000:00:04.0`，处于 PROMISC、UP、xdpgeneric，无 IPv4 地址。管理口使用 QEMU user 网络和 `restrict=on`，仅转发 127.0.0.1 的两个随机端口。数据口连独立 hub，`hub 25 is not connected to host network` 符合隔离设置。
- 稳定状态为 ipe_httpd 监听 TCP 443、ipe_mgd 监听 TCP 6000。panaos 的 UDP 套接字在 disk1、disk3、serial1 分别为 63146、65231、64457，按动态端口记录。Dropbear 在启动早期监听 TCP 22，随后被启动脚本停止。6000、22 和 UDP 均未转发。端口 80 没有来宾监听，curl 报 `Recv failure: Connection reset by peer`，响应为 0 字节。宿主机的转发监听本身不能证明来宾服务已就绪。
- 用 curl 的 `--connect-to` 固定连接服务器回环端口，保持 Host 为 192.168.0.200。仅在本次隔离环境使用 `-k`，没有验证证书信任。HTTPS `GET /` 收到 `HTTP/1.1 302 Found` 和 `Location: /login/login.cgi`，正文 184 字节。该登录页返回 `HTTP/1.0 200 OK`，正文 4,698 字节。两轮成功启动的登录页正文 SHA-256 均为 `f4db360a4831572662aed206472865def520f210378aa906f91064b23ce55ae9`。
- 两份 HTML 响应没有 Content-Length 或分块标记。收到结尾后 curl 8.18.0 / OpenSSL 3.5.5 仍报 `curl: (56) OpenSSL SSL_read: OpenSSL/3.5.5: error:0A000126:SSL routines::unexpected eof while reading, errno 0`。根页面省去显式 Connection 头复测仍然如此。Python http.client 独立 GET 两个页面，均读至 HTML 结束，正文与 curl 逐字节相同。现象与 TLS 连接收尾有关，未做抓包确认。登录页引用的 `/img/logo.png?v=1` 返回 200，标明 Content-Length 7383，实际 7,383 字节，curl 退出 0。
- `probes.txt` 记录 curl 命令、返回码、stderr 和 stdout。每轮的 `*.raw` 保存 HTTP 头和正文，`*.verbose`、`*.exit` 保存诊断和退出码。图片单独保存为 `logo.headers` 和 `logo.body`。独立复核见 `http-client.json` 与 `*.python-body`。

## 启动异常与边界

- `console.log` 第 443 行进入运行级别 3。第 458 行出现 `read: Operation not permitted`，日志未注明读取对象。第 470–477 行原生 XDP 不受支持并出现 `Failed to create xsk socket.`、`PANIC: fail to load module "ifxdp"` 及 `Current panaos 483 exit!`。这是应用首次启动退出。随后另一个 panaos 进程运行，第 511 行显示 `***PANAOS IS READY!***`，后续快照显示 `cfgload=1` 和通用 XDP。未验证原生 XDP 或真实流量处理。
- 第 526–528 行记录 `bind: Address already in use`、`socktfd=[-1/4]` 及 `ipe_httpd is started!`。无法仅凭日志判定失败的套接字。实测 netstat 显示 `:::443`，IPv4 转发 GET 可达。另有 `stty: 'standard input': Inappropriate ioctl for device`，第 540–544 行可见 Dropbear 停止、管理口链路就绪及登录提示。
- 原始采样以 `ttyS2.log` 为准。顶层 `netstat.txt`、`ss.txt`、`network.txt` 来自 serial1 最后一个完整快照。`netstat-all.txt` 保留各阶段样本。`host-ss.txt` 只列本轮 QEMU PID，`usernet.txt` 与 `ports.json` 来自 QMP。顶层各文件均对应最后一轮，指定探测器的 `boot.*` 单独保留。

## 核验与清理

两个成功轮次各采集 11 组快照，均有 9 组报告 `cfgload=1`。最后采样时 guest uptime 分别为 135.28 和 137.92 秒。两个 HTML 响应和 PNG 的跨轮次正文比对均通过。各轮 PID、时间区间、退出码及正文摘要见 `verification.txt`。

已通过来宾 SysV 的 Ctrl-Alt-Delete 处理程序请求重启，配合 `-no-reboot` 退出。最后一轮于 2026-12-28 19:23:53 UTC 回收。各轮 PID 存活区间不重叠。`pgrep -a qemu-system` 确认本任务无残留，服务器上其他任务的 VM 未操作。`qemu.before` 和 `qemu.after` 中其他任务只保留 PID 和程序名。上述转发端口现已失效。`_work/` 连同虚拟盘已删除，样本 SHA-256 前后一致。见 `cleanup.log` 和 `sample.*.sha256`。
