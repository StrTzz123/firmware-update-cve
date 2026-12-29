# TEW-921DAP 2.17B02 全系统仿真记录

**2026-12-28 在 Tsinghua 上完成了固件用户空间启动，管理页可访问。** 使用 QEMU ARM64 virt 和 OpenWrt 通用内核。原始 `/init`、`/sbin/init`、`procd` 及服务脚本正常进入运行阶段。最终轮不需要手动设置来宾地址或补启 Web 服务。管理页的 HTTP 和 HTTPS 正文均与解包文件一致。未登录、未提交升级请求或写入闪存。

## 最终结果

| 来宾服务 | 本次服务器回环转发 | GET / | GET /main.html |
| --- | --- | --- | --- |
| 192.168.10.100:80，uhttpd | 127.0.0.1:43813 | 200，2509 字节 | 200，10028 字节 |
| 192.168.10.100:443，uhttpd | 127.0.0.1:58889 | 200，2509 字节 | 200，10028 字节 |

以上转发仅在运行期间有效。curl 使用 HTTP/1.1、`Host: 192.168.10.100` 和 `Connection: close`，HTTPS 使用 `-k`，没有验证证书信任链。两个路径的响应均同时带 `Content-Length` 与 `Transfer-Encoding: chunked`。表内是去掉分块编码后的正文长度，逐字节比对和 SHA-256 见 `verify.txt`。原始响应含头部及分块边界，分别见 `http-root.http`、`https-root.http`、`main.http` 和 `main-tls.http`。对应的 `.stderr` 为空。命令、返回码及合并输出见 `probes.txt`。

| 来宾监听端口 | 进程与范围 |
| --- | --- |
| TCP 80、443、12250 | uhttpd。管理站点根目录为 /www，门户实例为 /www/icp。均有 IPv4 和 IPv6 监听。 |
| TCP 2601、8080、8090、65300 | zebra 监听 2601，stat_timer 监听 8080 和 8090，bulkagent_smac 绑定 192.168.10.100:65300。 |
| UDP 137、161、5355、64515、64615 | 依次为 nmbd、snmpd、llmnr、cdp、utility_server。 |
| UDP 9900、9902 | 仅来宾回环，分别为 hostapd 和 wpa_supplicant。 |

其余端口仅根据来宾 `netstat -lntup` 记录，未转发或验证业务功能。管理实例的参数中可见 `-l /json -L /www/json/route.lua`。本次只检查了上述两个 GET 路径，不能据此判断动态接口、浏览器交互、鉴权或升级流程是否可用。

## 样本与解包

- 通过 `ssh -o BatchMode=yes Tsinghua` 进入服务器，工作目录为 `~/lab_runs/B14-17/`。以下时间均按服务器时区 UTC+8。固件启动中会自行校时，来宾 syslog 的日期会跳变。时序请优先参考 `run.json` 和内核启动秒数。
- `sample.fw` 长 32,089,046 字节，SHA-256 为 `f2398e28a58594820f09cd883f179d41b73c9eae035c928bda5d5227a3b24d3b`。外层 ZIP 含升级说明、发行说明和 `TEW921DAP_FW2.17B02.bin`。内层为 FIT，在偏移 0x858 处有 260 个 128 KiB 的 UBI 擦除块。只提取数据，没有执行刷写脚本。
- 用 7z、dd 和 ubireader 分离 kernel、wifi_fw、ubi_rootfs 和空的 rootfs_data。两个有效文件系统均为 SquashFS 4.0、XZ 压缩。原镜像 kernel 是 OpenWrt Linux 4.4.60 FIT。用户空间标识为 OpenWrt Chaos Calmer 15.05.1，目标 `ipq/ipq60xx_64`。BusyBox、init、procd、uhttpd 和 CGI 均为 ELF64 小端 AArch64，解释器为 `/lib/ld-musl-aarch64.so.1`。
- `unsquashfs` 创建字符设备 `/dev/console` 时权限不足，退出码 2。通过 newc 记录在 initramfs 内恢复了 5:1 的 console，另加 1:3 的 null，无需在宿主创建设备。完整目录、原始权限、文件类型和 ELF 头见 `layout.txt`。解包原文见 `inspect.log`、`inner.log`、`extract.log`、`ubi.log`。

## 启动尝试

1. 在 `~/IotAgentQemu` 下按要求执行原探针，参数为 `--rootfs ~/lab_runs/B14-17/_work/rootfs --probe "GET /" --json ~/lab_runs/B14-17/out/boot.json`。识别到 aarch64、UCI、`/usr/sbin/uhttpd`，返回 `UnsupportedArch`，退出码 1，未启动 VM，无 host_port 或响应。脚本在写 JSON 的分支前退出，所以将已验证为 JSON 的原始 `boot.log` 逐字节复制为 `boot.json`。
2. `debian/` 保留首次自建全系统运行。Debian 6.1.0-50-cloud-arm64 加对应 virtio 模块后能完成 procd 初始化，门户 uhttpd 监听 12250。管理实例启动及补启均报 `Lua handler had runtime error, unable to continue`、`Error: bad light userdata pointer`，未监听 80 或 443。回环转发 50225、39579 的 curl 分别报错 56、35。现象与旧 LuaJIT 对虚拟地址范围的兼容性问题相符，Debian 内核为 48 位虚拟地址。换内核还改变了其他配置，未单独证实根因。
3. `armvirt-gzip/` 保存使用 OpenWrt 22.03.7 armvirt/64 内核和 gzip initramfs 时的失败。串口明确报告 `Initramfs unpacking failed: compression method gzip not configured`，随后 VFS panic。QEMU 进程返回 0 仅表示模拟器通过重启路径退出。
4. 保持同一份归档内容，用 `gzip -dc` 解成未压缩 newc CPIO 后重试。最终运行记录直接放在 `out/`。

## 运行方式与证据

- 服务器 QEMU 10.2.1，`virt`、Cortex-A57、TCG、2 vCPU、768 MiB。最终内核为 OpenWrt armvirt/64 Linux 5.10.221。内核与辅助 BusyBox 下载到工作目录，按发行包 SHA-256 校验，未安装到宿主。路径及校验信息在 `kernel.txt` 和 `environment.txt`。
- `pack.py` 保留固件文件和符号链接，在 RAM 内提供根文件系统和供初始化脚本读取的 /rom 副本，另放入 Wi-Fi 卷文件。/rom 是文件副本，没有模拟实际只读卷或 overlay 持久化。`early.sh` 临时挂载 proc、sysfs，接入 virtio 日志端口，启动观察脚本后卸载临时挂载，执行原始 /init。辅助 BusyBox 单独位于 /lab，固件自己的 /bin/busybox、Web 二进制和网页均未替换。
- `run.py` 仅使用受限的用户态网络和服务器回环转发。完整参数见 `qemu.cmd`。最终一次在 18:27:40 至 18:29:35 运行，持续约 115 秒。串口 `console.log` 显示 8.96 秒进入 procd init，45.12 秒 eth0 已在 br-lan 转发。来宾约 64 秒时可见 80、443、12250 监听。约 84 秒时已有 /tmp/done，`logread.log` 记录 `procd: - init complete -` 和 DHCP 租约。约 89 秒后开始宿主 HTTP 验证。
- `guest.log` 包含独立 virtio 串口的分阶段进程、接口、ubus、netstat、logread 和 dmesg 输出。`netstat.original.txt` 是补启动作判断前的状态，`netstat.measured.txt` 对应探测前，`netstat.txt` 为最后快照。`watch.sh` 的备用网络和 Web 启动分支在最终轮均未触发。`run.json` 记录 PID、转发、探测和退出状态。`qemu.log` 记录宿主模拟器输出，`dmesg.log` 为来宾内核日志。
- 仿真板型为 `linux,dummy-virt`。日志仍有 `Cannot access MTD device /dev/mtd8: No such file or directory`、`invalid GPIO 20`（另有 21、23）、`Failed to connect to the switch`、`hyd: ERROR: Bridge is not attached`、`/lib/lua/luawrp: not found` 以及一个 bulkagent 进程的 `bind error!!!`。另一进程实际监听了 65300。未复现 IPQ 板级交换芯片、射频、闪存布局、引导加载器和原厂内核。Wi-Fi 进程存在也不能证明无线数据通路可用。

## 复现与清理

在 SSH 客户端执行以下命令可按成功路径重新运行。脚本会重新下载带校验值的内核和静态 BusyBox，需要服务器能够访问记录中的镜像站。脚本使用新的 `out/replay-*` 目录并分配临时回环端口。若已有 `_work`，脚本会退出并保留该目录。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-17/out/commands.sh'
```

`debian/commands.sh` 可单独复现第一种内核的运行。失败的压缩包尝试对应 `armvirt-gzip/qemu.cmd`，传入的是 `initrd.gz`。本次逐步执行各阶段，已检查汇总脚本语法。三次 QEMU PID 依次为 3820333、1453808、1646884，运行时段互不重叠，均已退出。清理时使用 `pgrep -a qemu-system` 核对，保留其他任务的进程。已删除 `_work/`，原始样本校验值未变。详见 `cleanup.txt`。
