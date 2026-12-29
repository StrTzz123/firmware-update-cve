# B06-22 · AirLive AC1200R 1.17 固件启动记录

**原厂用户空间已启动到控制台，管理 Web 服务可达。** 以 Debian Malta 内核运行固件自己的 BusyBox init、rcS 和 Lighttpd。未认证的 `GET /` 收到完整的 HTTP 401 和 Airlive Basic 认证挑战。无线、交换芯片、WAN 和真实闪存环境未复现。已验证的范围到 Web 认证入口为止，未登录、未提交升级、未写闪存。

本次操作均通过 `ssh -o BatchMode=yes Tsinghua` 在服务器的 `~/lab_runs/B06-22/` 下执行。服务器记录使用 UTC+08，HTTP Date 使用 GMT。实测在服务器时间 2026-12-29 凌晨完成。下列端口为运行时动态分配，退出后不会保留。

## 首先看哪些文件

- `console.log` 是最终验证轮从内核启动到控制台的 ttyS0 原始日志。`observer.log` 是 ttyS1 原始输出，含三次 ps、ifconfig、挂载、模块、netstat、套接字记录及 dmesg。单独的 `dmesg.log`、`ifconfig.txt`、`netstat.txt` 和 `sockets.txt` 均按字节截取自这份日志。
- `probes.txt`、`repeat-probes.txt` 是两次 curl 的完整响应，保留状态行、头部与正文。`curl.stderr` 和 `repeat-curl.stderr` 保存请求和连接过程。对应的命令、进程、耗时、转发参数见 `curl.txt`、`repeat-curl.txt`、`run.json`、`qemu.txt`。
- `boot.json` 和 `boot.log` 仅表示第一次自动探针的结果。后续各轮独立保存，没有用成功结果覆盖首次失败。
- `layout.txt` 含归档结构、固件版本、file 和 readelf -h 输出、完整文件清单及符号链接目标。`environment.txt` 保存工具版本、内核及模块哈希。

## 启动过程与对照

| 轮次 | 服务器回环地址 → 来宾端口 | 实测 |
|---|---|---|
| emu_boot_probe.py | 49185 → 80，55071 → 443，34569 → 8080 | BootFail，80 没有监听，GET / 连接被重置。配置了转发的端口不代表已有服务 |
| native/ | 58439 → 80 | 预先挂载 proc、sysfs、devtmpfs、devpts，原厂启动过程中缺少运行配置，curl 退出码 56 |
| vendor/ | 33165 → 80 | 改由原厂 rcS 挂载，自动启动 Lighttpd，首次收到 401 |
| verify/ | 35841 → 80 | 独立冷启动，运行 74.54 秒，两个 GET / 均收到 401。顶层日志取自这一轮 |
| replay-URKQyzUY/ | 46929 → 80 | 清理后由 commands.sh --verify 从 sample.fw 重新解包启动。两次 GET / 均为 401，见 replay-test.log 和该目录的 run.json |

### 自动探针

按要求从 `~/IotAgentQemu` 执行以下命令。脚本和工程源码均未改动。环境变量将缓存和临时文件放到本任务的 `_work/`，通过 `IOT_QEMU_MIPSEL` 指定 `out/probe-qemu.py` 给虚拟机命名、记录串口、限制用户网络出站并关闭 SLIRP IPv6。实际 QEMU 参数保存在 `probe-qemu.txt`。

```bash
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B06-22/emu_boot_probe.py \
  --rootfs ~/lab_runs/B06-22/_work/rootfs --probe "GET /" \
  --json ~/lab_runs/B06-22/out/boot.json > ~/lab_runs/B06-22/out/boot.log 2>&1
```

探针识别 mipsel / uClibc、`bus_mode=none` 和 `/sbin/lighttpd`。进程退出码 0，但 `ok=false`，`boot_s=36.847`。具体原因见 `probe-console.log` 第 194、317 行。探针在 /web 下启动 Lighttpd，未提供配置参数。原始错误如下。

```text
2026-12-28 17:55:18: (server.c.614) No configuration available. Try using -f option.
no TCP listener on guest port 80
ConnectionResetError: [Errno 104] Connection reset by peer
```

### 从原厂 init 启动

1. 自建 initramfs 的第一轮在进入原厂 init 前先挂载常规文件系统。BusyBox 和 nvd 运行，但 `native/console.log` 第 153 行的挂载阶段未打印 Success，第 206 行为 `opening configfile  /etc/lighttpd/lighttpd.conf failed: No such file or directory`。ttyS1 同时显示 /etc/lighttpd、/var/run、/var/log 缺失，netstat 为空。curl 的标准输出是空文件，错误保存在 `native/curl.stderr`。
2. 对照轮取消这组预挂载。引导脚本仅加载与 Malta 匹配的 mii、pcnet32，设置 lo 和 eth0，启动串口观察脚本，然后 `exec /sbin/init`。固件的 BusyBox 1.12.1 成为 PID 1，经 /etc/inittab 依次运行 `/etc/init.d/rcS sysinit` 和 `/etc/init.d/rcS start`。rcS 链接到原厂 /bin/easyedx。没有手工拉起 Web 服务，没有更改认证或替换固件程序。
3. 这时挂载、创建设备及回环初始化均打印 Success。原厂启动流程挂载 /proc，在 /tmp、/var、/dev、/etc 建立 ramfs。运行时出现与 /ro/etc 中同大小的 Lighttpd 配置文件，进程命令变为 `lighttpd -f /etc/lighttpd/lighttpd.conf`。这组对照支持预挂载干扰了原厂初始化的判断，未逐个拆分验证哪个挂载是触发条件。
4. `console.log` 第 148–159 行显示启动入口，第 213–220 行显示 LAN 服务返回 0、WAN 返回 -1，随后出现 `Please press Enter to activate this console.`。最终验证轮的观察脚本只读采集状态。三份快照的来宾 uptime 分别为 12.82、58.75、68.61 秒，PID 1、syslogd、nvd、lighttpd、house_keeper、Airlive_ipd 均在运行。

## 网络与 HTTP 证据

配置为 `qemu-system-mipsel -M malta -cpu 24Kf -m 256 -accel tcg`，内核为 `~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta`，网卡驱动来自同目录下的 `malta_419_modules/`。自建 VM 使用 PCnet 和受限用户网络，仅将来宾 TCP 80 转发到服务器 127.0.0.1 的动态端口。来宾 eth0 的 192.168.0.1/24 是仿真指定地址，另有 lo 127.0.0.1。只看到这两块接口。

| 来宾绑定 | 进程 | 最终验证轮证据 |
|---|---|---|
| 0.0.0.0 TCP 80 | lighttpd，PID 178 | /proc/net/tcp 中 0050 处于 LISTEN，inode 7509 对应 fd 4 |
| 0.0.0.0 UDP 4416 | Airlive_ipd，PID 180 | /proc/net/udp 中 1140，inode 7567 对应 fd 3。仅观察绑定，未转发或发包 |

三次 netstat 都显示上述端口。未见 TCP 443 或 8080 监听。两次 curl 在启动后约 17.49 和 62.90 秒完成，只请求 `GET /`，Host 为 192.168.0.1。两次退出码均为 0，原始响应各 530 字节，正文各 333 字节。关键头部如下。

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Basic realm="Airlive"
Content-Type: text/html
Content-Length: 333
Server: lighttpd/1.4.31
```

401 与固件的 Basic 认证配置一致，表明前端 HTTP 服务可以处理请求。未验证登录后页面、其他 CGI 或升级接口，不能据此判断升级流程已可用。

## 尚未复现的硬件与功能

固件中 LZMA 内核解压后为 Linux 2.6.36+，含 Ralink、MT7620 相关标识。QEMU 使用已有的 Debian 4.19.0-21-4kc-malta 内核启动原厂根文件系统，未运行原厂引导程序或 SoC 内核。原厂 edx_gpio、edx_events 和 edx_mac2ip 模块加载失败。串口第 162–214 行保留了以下报错。

```text
edx_gpio: version magic '2.6.36+ mod_unload MIPS32_R2 32BIT ' should be '4.19.0-21-4kc-malta SMP mod_unload modversions MIPS32_R2 32BIT '
insmod: cannot insert '/sbin/edx_events.ko': invalid module format
[trigger_cmd:46](No such device or address)unable to open edxdev
vconfig: can't open '/proc/net/vlan/config': No such file or directory
add bridge failed: Package not installed
interface eth2.1 does not exist!
interface ra0 does not exist!
insmod: cannot insert '/sbin/edx_mac2ip.ko': invalid module format
Starting L0300WANConfig.so...Done ! (ret=-1)
```

原厂程序创建了 /dev/edxdev 和 /dev/mtd* 节点，但 /proc/mtd 不存在。设备节点和 nvd 进程不足以证明底层驱动、闪存分区或持久化生效。仿真根文件系统驻留内存，未接入物理闪存，不适合据此验证写入、重启后版本或回滚。

## 提取方法与复现

外层 ZIP 内为 `Airlive_AC1200R_1.17_upg.bin`。CSYS 后偏移 0x14 处为 uImage，0x54 处为 LZMA 内核，0x110000 处为 SquashFS 4.0 LZMA。uImage 数据 CRC 与头部一致。固件版本文件标记 FW 1.17、BUILD 20160721160031。主程序为 ELF32 小端 MIPS-II、o32，动态加载器 /lib/ld-uClibc.so.0。

服务器的 unsquashfs 报 `Filesystem uses lzma compression, this is unsupported by this version`。按偏移截取后，7z 报告物理长度 4284416 和额外尾部 2 字节，仅裁去工作副本尾部。7z 解出 49 个目录和 484 个文件。按 `7z l -slt` 的归档模式恢复执行位和 135 个符号链接。/dev/console 在 newc 中生成为字符设备 5,1，未在宿主创建设备。详见 `unpack.log`、`squashfs.txt`、`modes.txt`、`kernel-info.txt`。

从本机执行以下任一条。默认重放探针及三轮自建实验，`--verify` 仅重跑成功配置并复测，`--layout` 仅解包与记录架构。每次重跑使用独立的 `out/replay-*`，需要保留 out 下的辅助脚本和各轮 start、observe。

```bash
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-22/out/commands.sh'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-22/out/commands.sh --verify'
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-22/out/commands.sh --layout'
```

各轮串行执行。脚本只终止自己启动的 QEMU，`qemu.log` 中的 signal 15 是采集完成后主动停止的记录。通过 `pgrep -a qemu-system` 按任务路径和 VM 名复核，其他任务的 VM 未操作。临时根目录、镜像工作副本、initramfs 和缓存均随 `_work/` 删除。原始样本校验见 `sample.sha256` 和 `cleanup.txt`。
