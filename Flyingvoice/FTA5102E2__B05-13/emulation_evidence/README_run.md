# B05-13 固件启动记录

运行地点为清华 Linux 服务器 `~/lab_runs/B05-13/`。经 `ssh -o BatchMode=yes Tsinghua` 执行。服务器为 UTC+8，日志中的 2026-12-29 凌晨对应洛杉矶 2026-12-28。所有端口均为当次运行记录。

## 结论

**全系统 QEMU 运行到了原厂用户态，HTTP 入口可用。** 采用替代内核、模拟网卡和易失性 NVRAM。固件自带的 BusyBox init 作为 PID 1 执行 `/etc_ro/rcS`，由原脚本调用 `goahead.sh` 启动 GoAhead。见 `console.log` 的 `start finish`、`webs start...` 和 `lan_ip=192.168.1.1`，以及 `diag-guest.log` 的 ttyS1 shell 与监听记录。

最终转发为 `127.0.0.1:39097 → 192.168.1.1:80`。第 120、145、165 秒的 `GET /` 均返回 `HTTP/1.0 302 Redirect`，`Location: /index.asp`。第 120 秒按此跳转执行 `GET /index.asp`，得到 `HTTP/1.0 200 OK`、`Server: GoAhead-Webs` 和 17,305 字节 HTML 正文，包含闭合的 `</html>`。响应 Date 来自固件自己的时钟，运行时间以服务器日志为准。虚拟机已关闭，转发已失效。

## 样本与启动环境

- `sample.fw` 共 8,192,916 字节。SHA-256 为 `c81bc7d26565c9b0d0a3816365a4b6802c3563c4a940c787ea1aa754470cee0f`。头标记为 `[fwr9202]`。固件 `etc_ro/dev.conf` 标明 FLYINGVOICE、FWR9202、V3.32，产品标识为 `fta5102_e2_flyingvoice`。
- 偏移 `0x60` 为 MIPS uImage，内核解压后的版本字符串为 2.6.36。偏移 `0x160060` 为 SquashFS 4.0/XZ，大小 6,563,009 字节。偏移 `0x7a3060` 还有独立 uImage。用 `unsquashfs -o 1441888` 解出 738 个文件、96 个目录和 147 个符号链接。详见 `binwalk.txt`、`extract.log`、`layout.txt` 和 `environment.txt`。
- BusyBox、GoAhead 与 ralink_init 均为 32 位小端 MIPS-II ELF，动态解释器为 `/lib/ld-uClibc.so.0`。`/sbin/httpd` 指向 `goahead`。仿真使用 QEMU 10.2.1、Malta、24Kf、单核 TCG、256 MiB RAM、Debian 4.19.0-21-4kc-malta 和由样本生成的 initramfs。未执行原厂引导器或板载内核。
- 用 bwrap 隔离网络，服务器文件系统只读挂载，仅开放任务目录写入。临时文件、缓存及 /tmp 重定向到任务目录。自建 VM 额外使用 `restrict=on`，只转发 HTTP 到隔离网络命名空间的 127.0.0.1。curl 在同一命名空间内执行，绕过代理，不提供凭据。设备自行发起的外网配置请求无法出网。

## 按顺序进行的四次启动

1. **指定工具**。在 `~/IotAgentQemu` 下运行 `emu_boot_probe.py --rootfs …/_work/rootfs --probe "GET /" --json …/out/boot.json`。只通过 QEMU 启动包装器记录串口，没有改动工具。Python 退出码 0，但 40.1 秒后判定 `BootFail`，`ok=false`。工具分配的主机到来宾映射为 55207→80、46415→443、54305→8080。原文为 `no TCP listener on guest port 80` 与 `ConnectionResetError: [Errno 104] Connection reset by peer`。GoAhead 已执行，`probe-console.log` 第 323–351 行显示 `fv_nvram_init: No such file or directory` 和 `initWebs: failed to convert  to binary ip data`，LAN 地址为空。见 `boot.log`、`boot.json`、`boot.rc`、`probe-qemu.txt`。
2. **native**。自建 initramfs 并进入原厂 init。原 BusyBox 的 insmod 加载 Malta 模块时报 `insmod: can't handle sections of type 1879048181`，随即 `Cannot find device "eth0"`。rcS 报 `insmod: nvram_test.ko.o: module not found`。虽有设备节点，读写仍报 `fv_nvram_init: No such device or address`。样本实际带有 `nvram_test.ko`，其 vermagic 为 2.6.36，与 4.19 内核不匹配。75 秒窗口内没有观察到 80 监听，127.0.0.1:37207 的三次请求均超时。原 BusyBox 也没有 netstat，保存了 /proc/net 原文。
3. **compat**。用 `nic.S` 在来宾内加载与内核匹配的 mii 和 pcnet32 模块，eth0 改名为 br0。它是单块模拟网卡，没有复现物理交换机。以 `nvram.c` 生成的兼容库在来宾内用 `/lab/state` 保存配置。默认值由固件脚本写入，读取到的 LAN 为 192.168.1.1/24，Web 端口为 80。只实现常用键值读写，关机后丢失。约 82.72 秒采样时可见 DNS，103.43 秒采样时已见 TCP 80 和 443。主机 127.0.0.1:52503 前两次请求连接重置，第 120、145、165 秒请求均得到 302。外加的诊断工具此轮因加载器差异报 `Standalone execution is not enabled` 和 `can't handle reloc type 0x7e`，端口由来宾 /proc/net 确认。
4. **diag**。沿用上述环境，给外部诊断 BusyBox 的临时副本指定其配套加载器和库。该工具取自服务器 `~/datasets/ac1206/squashfs-root`，只用于 netstat。样本的 BusyBox、GoAhead 和启动脚本均保持原样。保存来宾 netstat、进程、接口、socket inode 与原始 HTTP，并根据实际的 Location 再请求一次页面。前两次请求在 Web 服务就绪前遇到连接重置。最终的 168.10 秒采样仍有监听，QEMU 于 174.15 秒受控退出。

## 网络与原始证据

最终采样时来宾的 `br0` 为 192.168.1.1/24，`lo` 为 127.0.0.1。下表按来宾 socket inode 与进程的文件描述符关联。UDP 为绑定记录。

| 程序 | 来宾端口 | 观察范围 |
|---|---|---|
| GoAhead | TCP 80、443，IPv4 | 80 已确认页面，443 仅确认监听 |
| dnsmasq | TCP/UDP 53，IPv4 和 IPv6 | 监听与绑定 |
| udhcpd | UDP 67，IPv4 | 绑定 |
| telnetd | TCP 23，IPv6 通配地址 | 仅记录监听，未转发或连接 |
| provision | UDP 55619，IPv4 | 本次的临时绑定，端口可能变化 |

- 原始串口是 `diag-console.log` 和 `diag-guest.log`。前者按字节复制为 `console.log`，第 173–174 行记录 init，第 614 行为启动完成标记，第 626–644 行为 Web 启动信息。后者含每轮来宾 uptime、ps、ifconfig、套接字表、部分进程的 fd 和 LAN 配置。
- 来宾旧版 netstat 报 `bogus data on line 2` 等解析错误，最后完整采样的原文保存在 `guest-netstat.txt`。将同一采样的四张表原样提取到 `guest-proc/net/`，在只读隔离的 /proc 下分别运行服务器的 netstat 和 ss，输出为 `netstat.txt` 和 `guest-ss.txt`。另见 `listeners.tsv`、`socket-owners.txt`、`ps.txt`、`ifconfig.txt`。主机转发监听的实时 ss 输出单独保存在 `ss.txt`。
- 各轮 `*-run.log` 包含实际 QEMU 命令、PID、curl 命令、时间、返回码与回收记录。自建轮次的 `*-curl-*.txt` 按请求计划秒数命名，保留单次输出字节。`diag-index.txt` 包含响应头与完整 HTML。`probes.txt` 逐文件汇总，`summary.json` 提供机器可读的摘要。串口可能包含固件自行打印的敏感配置，输出目录限当前用户访问。

## 适用范围和复现

原厂 NVRAM 驱动、MTD 分区、GPIO、无线与交换芯片、看门狗和部分防火墙模块未能复现。`/proc/mtd` 缺失，串口可见 `watchdog open failed`、`mii_mgr: ioctl error`、`/dev/gpio: No such device` 等。可继续验证匿名 Web 入口和页面兼容性。未登录、未提交配置、未上传升级包，也未验证刷写、重启持久化、语音与外网服务。

在同一服务器执行下列命令可依次复跑。保留服务器现有的工具、内核、模块和诊断 BusyBox 依赖。每次复跑会重新解包，创建独立的 `out/replay-*/` 记录，端口和启动耗时可能变化。

```bash
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-13 && bash out/commands.sh'
```

`commands.sh` 调用同目录内的打包、仿真和记录脚本。启动入口与采样逻辑见 `guest-*.sh`。本轮各阶段均在服务器实际执行，汇总后的重放脚本已做语法检查，未整体再跑一遍。任务 VM 串行启动，全部退出后用 `pgrep -a qemu-system` 复核。只保留无关进程的 PID 和程序名，不终止其他任务。临时目录与镜像已清理，样本校验见 `cleanup.txt` 和 `sample.sha256`。
