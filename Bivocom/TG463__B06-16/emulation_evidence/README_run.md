# B06-16 · Bivocom TG463 固件仿真记录

**固件用户空间启动完成，LuCI 登录页可访问。** 在清华服务器 `Tsinghua`（主机名 `manakaao`）上运行 QEMU 全系统仿真。使用 Debian Malta 内核和固件原有的 OpenWrt 15.05 根文件系统。固件自己的 `/sbin/init` 进入 `procd`，运行启动服务，串口和系统日志都报告完成。测试止于未登录的页面，未提交表单、上传固件、写入闪存或验证升级。

本次工作目录为服务器上的 `~/lab_runs/B06-16/`，下面的文件引用均相对于 `out/`。时间以服务器记录为准，主机日期为 2026-12-29，时区为 UTC+08。来宾的系统日志、HTTP Date 和主机时钟可能不同，比较启动时间时使用内核单调时间或 `vm.log` 的相对秒数。

## 结果与证据

| 运行顺序 | 环境 | 服务器回环端口 → 来宾 TCP 80 | 观察到的结果 |
|---|---|---|---|
| 1 | 原探测工具，首次解包 | 50081 | `ReachOK`，`GET /` 返回 403，见 `initial/boot.json` |
| 2 | 原探测工具，恢复镜像权限 | 53799 | `ReachOK`，`ready=true`，`boot_s=15.7`，`GET /` 返回 200，见 `boot.json` 和 `boot.log` |
| 3 | 自建 Malta，首次运行固件 init | 48663 | 用户空间启动，只有回环接口，curl 超时，见 `no_nic/` |
| 4 | 自建 Malta，提前挂载 proc 并加载网卡 | 44489 | 固件启动完成，首页和 LuCI 均返回 200，见根目录的 `console.log`、`observer.log` 和 `probes.txt` |

上述端口均为运行时临时分配。第 2 轮工具还配置了 52673 → 443 和 57877 → 8080。转发规则本身无法证明来宾服务已监听。工具在返回时关闭虚拟机，因此另外运行了带双串口的固件启动流程。各轮按顺序执行。

### 启动与网络

- 第 4 轮使用 QEMU 10.2.1，`qemu-system-mipsel -M malta -cpu 24Kf -m 256 -accel tcg`。内核为 `~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta`。具体命令、参数、进程号、时间和退出状态见 `vm.log`，内核、驱动和 initramfs 哈希见 `pack.log`。
- `pack.py` 按原文件权限和符号链接生成内存中的根文件系统，在归档内添加 4 个引导设备节点、2 个网卡模块和 2 个辅助脚本。没有改写厂商二进制、网页、UCI 配置或 rc.d 脚本。来宾运行时的写入随关机丢弃。
- `guest-start.sh` 先挂载 proc，使用 `/sbin/insmod` 加载对应内核的 `mii.ko`、`pcnet32.ko`。为 `eth0` 配置 `192.168.1.1/24`，卸载临时 proc，启动只读观察脚本，再由 `exec /sbin/init` 交回 PID 1。原机 LAN 与 WAN 配置分别依赖 `eth2.1`、`eth2.2`。仿真使用单张 PCnet 网卡和 `restrict=on`，只将 HTTP 转发到 `127.0.0.1`。
- `console.log` 第 147、160、170、174、182 行分别记录了约 4.33 秒时网卡链路建立、5.51 秒进入 preinit、10.01 秒进入 ubus、11.04 秒进入 procd init 和厂商 `System boot complete !!!`。完成标记没有内核时间戳。主机在 +42 秒同时观察到完成标记和 TCP 80 监听。
- 第 4 轮 `observer.log` 为 ttyS1 原始输出，四次采样对应来宾运行约 10.69、23.17、39.71、59.90 秒。末次采样见 `ps.txt`、`netstat.txt`、`network.txt`、`mounts.txt`、`syslog.txt`。其中 PID 1 为 `/sbin/procd`，可见 `ubusd`、`netifd`、`confd`、`monitord`，`/tmp/sys_booting` 已移除，系统日志包含 `procd: - init complete -`。

| 来宾监听 | 进程 | 核实范围 |
|---|---|---|
| TCP 80，IPv4 和 IPv6 | uhttpd，PID 824 | 回环转发后实际访问 |
| TCP/UDP 53，IPv4 和 IPv6 | dnsmasq，PID 782 | 仅观察监听 |
| TCP 23，`:::23` | telnetd，PID 810 | 仅观察监听 |

末次 `netstat -lntup` 未显示 443、8080 或 22。虽然配置声明了 HTTPS 443，启动脚本要求的 `/lib/libustream-ssl.so`、默认证书和密钥在解包树中均未发现，详见 `firmware.txt`。进程参数中出现 `-u /ubus`，本次未对该接口发送请求。

### HTTP 原始输出

两次 curl 都使用服务器本机的转发地址，设置 `Host: 192.168.1.1`、`Connection: close`，禁用代理，保留响应头与原始分块。命令和输出合并见 `probes.txt`，原始字节单独保存。两个 curl 的退出码均为 0。

| 请求 | 状态 | 含响应头的字节数 | 正文字节数 | 核实内容 |
|---|---|---:|---:|---|
| `GET /` | 200 OK | 613 | 419 | `index.http` 与固件 `/www/index.html` 正文相同，HTML meta refresh 指向 `/cgi-bin/luci` |
| `GET /cgi-bin/luci` | 200 OK | 2185 | 2030 | `luci.http` 为完整分块响应，含 `Authorization Required` 和登录表单 |

`verify.py` 核对 HTTP 状态、长度、分块终止、登录表单、PID 1、完成标记、来宾地址和退出记录。结果见 `verify.txt`。登录后页面和升级流程尚未测试。

## 镜像及诊断经过

- `sample.fw` 为 10,897,910 字节的 ZIP，SHA-256 为 `8a2a7f85993151dd295b937d41d77a0008fc6eae6b68b3df6849145acfa10da6`。其中 `Standard Firmware of TG463/Bivocom463-63.1.0.21.img` 为 11,009,984 字节。偏移 0 有 MT7621 Linux 3.10.14 uImage，`0x1fffc0` 为根文件系统 uImage 头，`0x200000` 为小端 SquashFS 4.0，XZ 压缩。
- `layout.txt` 保存归档、binwalk、文件树、权限、链接与主要程序的 `file` 和 `readelf -h`。包括 init、procd、BusyBox、uhttpd、Lua 和升级相关 ELF。程序为 MIPS32 小端 o32，动态加载器为 `/lib/ld-uClibc.so.0`。解包共 1,605 个普通文件、140 个目录、435 个链接。与 `squashfs.txt` 逐项比对，权限、普通文件大小、链接目标均匹配，见 `layout_check.txt`。
- `unsquashfs -s` 显示 `xz: error reading stored compressor options from filesystem!`，退出码 0。该提示出现在超级块信息查询，实际解包成功。原文见 `superblock.log`、`unpack.log`。
- 首次在 umask 077 下解包，首页权限变为 0600、LuCI 入口变为 0700。探测工具会将有正文的 403 识别为 `ReachOK`。在私有的 `_work/` 内仅对解包命令使用 umask 000，恢复原有 0644 和 0755 后同一 GET 得到 200。可对照 `modes.txt` 和 `initial/boot.log`。
- 自建首轮在加载模块前未挂载 proc，默认 insmod 报 `failed to open /proc/modules`，随后 `ifconfig: SIOCSIFADDR: No such device`。来宾内部已有 uhttpd 监听，转发没有可用的 eth0。原文见 `no_nic/console.log`、`no_nic/network.txt`、`no_nic/index.stderr` 和 `no_nic/qemu.stderr`。修正后的第 4 轮已建立链路并收到 HTTP 响应。

## 硬件限制

Malta 与 TG463 的 MT7621 硬件不同。本次以兼容内核直接启动 initramfs，未运行原厂引导加载器或镜像内的 3.10.14 内核。串口有 `hexdump: /dev/mtdblock6: No such file or directory`、`cat: can't open '/proc/device-tree/model': No such file or directory` 和 `Fails to get phy register, No such device`。观察日志还有 `/proc/mtd` 缺失、GPIO 导出失败和 WAN 离线。可据此验证未登录的 Web 入口，不能据此判断硬件身份读取、真实闪存分区、持久化、联网或刷写重启是否兼容。

## 复跑与清理

从客户端执行以下命令。第一条只校验已有记录，第二条在服务器重新解包并依次启动工具和厂商 init，写入新的 `out/replay-*` 目录。原始记录保留在原处。若要重现两次排障试验，可在第二条命令的 `commands.sh` 后加 `--with-failures`。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-16/out/commands.sh --check'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-16/out/commands.sh'
```

`commands.sh` 使用原有环境、工具和内核。它要求能创建新的 `_work/`，防止覆盖已有工作区。辅助脚本与记录放在一起。每轮结束后用 `pgrep -a qemu-system` 按本任务路径筛选，避免干扰共享服务器上的其他虚拟机。第 4 轮对本轮子进程发送 SIGTERM 并等待退出，`qemu.stderr` 的 signal 15 对应正常清理。原始运行清理和样本复核见 `cleanup.txt`。

### 独立复跑验证

清理后又通过 `commands.sh` 默认模式复跑成功，完整记录在 `replay-WqiR8o50/`。工具在服务器端口 37871 返回 `ReachOK` 和 HTTP 200，随后自建虚拟机在 42125 返回相同的首页和登录页。两次自建成功运行的 initramfs、首页正文及 LuCI 解码正文的 SHA-256 均分别一致。复跑的 `verify.txt` 记录 PASS，`cleanup.txt` 确认样本校验通过、任务虚拟机无残留、临时目录已删除。末次复核见 `final_check.txt`。
