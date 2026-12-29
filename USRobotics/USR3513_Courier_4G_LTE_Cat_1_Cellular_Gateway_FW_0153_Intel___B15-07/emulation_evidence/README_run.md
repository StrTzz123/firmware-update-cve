# B15-07 固件全系统仿真记录

**原厂内核和用户空间能进入多用户模式，Web 首页可达，设备初始化仍有 6 个失败单元。** 推荐用 [fat32/](fat32/) 中的分区卡方案。2026-12-28 最后一轮在服务器 UTC 12:38:23 至 12:40:01 运行。来宾 37.678 秒到达 `multi-user.target`，systemd 报告 40.222 秒完成启动。服务状态和原始请求分别见 [state.txt](fat32/state.txt) 与 [probes.txt](fat32/probes.txt)。

**测试边界**　仅从远端宿主机回环地址匿名请求 `GET /`，返回 HTTP 401 和 Basic 认证提示。未尝试登录、上传固件、触发升级或检测真实硬件功能。443 仅核实监听。升级监控处于运行状态，升级流程的兼容性仍待验证。

## 样本与环境

- 通过 `ssh -o BatchMode=yes Tsinghua` 进入 Linux 主机 `manakaao`。工作目录为 `~/lab_runs/B15-07`。本记录中的相对路径均以 `out/` 为基准。
- `sample.fw` 是 62,286,075 字节的 ZIP，SHA-256 为 `8830b1364f14585f99bf648a400aba1ae9583f96579b50a66aeff9f38a727471`。运行前后校验一致。
- [package.txt](package.txt) 记录原厂 GRUB 配置、ext3 元数据、initramfs 和模块列表。ZIP 中的 `image-lspeed-quark.ext3` 为 300 MiB，`/sbin/init` 指向 `/lib/systemd/systemd`。[layout.txt](layout.txt) 包含 ZIP 列表、6,164 个导出项及 systemd、BusyBox、lighttpd、ipstack、gpioman 的 `file` 和 `readelf -h` 输出。主程序均为 ELF32 小端 Intel 80386。
- `debugfs rdump` 把目录导出到 `_work/rootfs` 供工具识别。普通用户无法复原原 UID/GID，原文 `Operation not permitted while changing ownership` 见 [extract.log](extract.log) 与首个采集版的 [collect.log](collect.log)。QEMU 使用写入模拟卡的原始 ext3 镜像副本，保留了镜像内的所有权。最终卡中根镜像在开机前与解包结果的 [SHA-256 一致](fat32/root-image.sha256)。
- 使用 QEMU 10.2.1 的 `qemu-system-i386`，PC i440FX、TCG、qemu32、1 vCPU、512 MiB RAM。直接加载 ZIP 内 `bzImage`，Linux `3.14.28-ltsi-yocto-standard`，PID 1 为 systemd 216。没有执行板载 EFI 或 GRUB。详见 [kernel.config](kernel.config)、[uname.txt](fat32/uname.txt) 与 [mounts.txt](fat32/mounts.txt)。

## 启动过程

| 顺序 | 配置 | 实际结果与证据 |
|---|---|---|
| 工具 | 从 `~/IotAgentQemu` 调用指定 Python 和 `emu_boot_probe.py`，参数含 `--probe "GET /"` | 识别为 x86 与 `/usr/sbin/lighttpd`，返回 `UnsupportedArch`、退出码 1。未创建 VM，无 host_port 或 HTTP 响应。工具在写 JSON 前提前返回，故将 [boot.log](boot.log) 原样复制为 [boot.json](boot.json)。 |
| 1 | 原厂 initramfs，SDHCI 卡，`console=ttyS1,115200n8` | 已挂载外层卡和内层 loop0。出现 `Warning: unable to open an initial console.`，随后 PID 1 在 `switch_root` 退出，`Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000100`。见 [stock.console.log](stock.console.log) 第 305、328、330 行。 |
| 2 | 原厂 initramfs 和原始根镜像，`console=tty0`，保留 `earlyprintk=serial,ttyS1,115200,keep`，systemd 日志送入 kmsg | [tty0.console.log](tty0.console.log) 第 710、720 行显示 32.201 秒进入多用户模式、34.559 秒完成启动。40 秒观察上限触发 timeout，退出码 124。结果指向首轮控制台与模拟串口不兼容，未单独定位底层驱动原因。 |
| 3 | 512 MiB 整盘 ext3，新增临时采集服务 | [console.log](console.log) 记录 48.303 秒完成启动。回环 HTTP 成功收到 401。[units.log](units.log) 内升级监控报容量解析错误 19 次。 |
| 4 | 2 GiB MBR 卡，第一分区 FAT32，保留 ZIP 内全部文件 | [fat32/console.log](fat32/console.log) 第 323、713、723、845、871 行依次记录根镜像挂载、多用户模式、启动完成、USB 网卡转发、HTTP 采集窗口。401 正文与第 3 轮完全一致。该轮监控日志内容量解析错误为 0。 |

第 3、4 轮保留原厂 `/init`，在临时 initramfs 中增加 `/init-lab`。它沿用原厂找卡、挂载 loop0 和切换到 `/sbin/init` 的流程，只在切换前往来宾的 tmpfs `/run` 放入临时采集单元。见 [init.diff](fat32/init.diff)、[单元](fat32/b1507-observe.service) 和 [脚本](fat32/b1507-observe.sh)。采集服务记录状态并将 `usb0` 接入现有 LAN 桥，不替换 Web 程序、认证配置或升级脚本。原始日志同步到模拟卡，关机后在宿主机提取。

## 最终网络与 HTTP

固件网卡规则匹配 `eth*` 或 `eth1`，QEMU USB 网卡由 `cdc_ether` 识别为 `usb0`。采集前 `br0` 已有固件配置的 `192.168.10.250/24`，但无载波。执行 `ip link set usb0 up` 和 `ip link set usb0 master br0` 后链路就绪。详见 [接入前](fat32/interfaces.before.txt)、[接入后](fat32/interfaces.txt) 和 [bridge.txt](fat32/bridge.txt)。

| 来宾监听 | 进程或单元 | 核验范围 |
|---|---|---|
| 192.168.10.250 TCP 80、443 | lighttpd，PID 1098 | 仅 80 转发至宿主机 `127.0.0.1:18057` |
| [::] TCP 22 | PID 1 持有的 `sshd.socket` | socket 监听，未连接 |
| IPv4 和 IPv6 的 TCP、UDP 5355 | systemd-resolved | 来宾监听 |
| IPv4 UDP 67、21427 和 IPv6 UDP 18587 | dhcpd | 后两个是本轮观测值，前一轮端口不同 |

来源为 [netstat -lntup](fat32/netstat-p.txt)、[sockets.txt](fat32/sockets.txt) 与 [宿主机 ss](fat32/host-ss.txt)。本轮接入前、请求时和请求后的 `netstat -lntu` 各有独立快照。QEMU 用户网络使用 `restrict=on`，只转发上述 HTTP 端口。

服务器 UTC 12:39:36 发出 `GET / HTTP/1.1`，Host 为 `192.168.10.250`。curl 退出码 0，收到 `HTTP/1.1 401 Unauthorized`、`Server: Lightspeed` 和 `WWW-Authenticate: Basic realm="Password protected area"`。含头共 4,397 字节，HTML 正文 4,118 字节，长度与 Content-Length 相符。[curl.log](fat32/curl.log) 保留请求和传输过程，[probes.txt](fat32/probes.txt) 保留完整响应。两轮正文 SHA-256 及时间见 [result.json](result.json)。

## 升级监控和未完成的初始化

`upgradefw.service` 在最后一轮为 active/running，PID 290。其单元开头 3 行缺少段落头，systemd 报 `Assignment outside of section. Ignoring.`，不能假设其中的启动顺序已生效。[boot-context.txt](boot-context.txt) 摘录了相关单元和脚本。

首个采集版的 `firmup_mon.sh` 第 17 行反复报 `integer expression expected`。第 14 至 16 行依赖 `df -h` 输出中的字母 G 来分离使用率。512 MiB 卡的各列均以 M 显示，最终比较值混入设备名和容量。最后一轮按脚本引用的 `/dev/mmcblk0p1` 构造分区，用 FAT32 挂载 `/media/realroot`，内层仍为原厂 ext3。[df.txt](fat32/df.txt) 显示 2.0G 总量、1.7G 可用和 15% 使用率。[units.log](fat32/units.log) 在本次观察期内未再出现该错误。未对监控脚本做修改。

[failed.txt](fat32/failed.txt) 中有 6 个失败单元。

| 单元 | 证据与判断 |
|---|---|
| prepdevice、galileo-sketch-reset | [GPIO 日志](fat32/prepdevice-gpio.log) 显示 gpio8、gpio10 等设备文件缺失，mobile.sh 末尾写入失败。[peripherals.log](fat32/peripherals.log) 出现 `Shield reset input GPIO invalid or not specified (-1)`。PC 机型没有复现板级 GPIO。 |
| gpiomanager、ipstack | 日志反复出现 `System not initialize yet`，之后 systemd 记录 `start-limit`。与设备初始化未完成同时发生，尚未确定每个进程的具体依赖。 |
| systemd-modules-load | 加载 efivars 和 g_serial 时出现 `No such device`。 |
| xl2tpd | [peripherals.log](fat32/peripherals.log) 明确记录 `/etc/init.d/xl2tpd: line 36: start-stop-daemon: command not found`，退出码 127。 |

串口还记录了 udevadm settle 参数报错、90-lightspeed.rules 解析警告及 ttyS1 的 getty 重启。modemmanager 也有重启记录，未验证移动网络。关机前采集脚本已执行 sync。两次采集版关机时外层介质仍被根镜像占用，出现 `Could not unmount /media/realroot: Device or resource busy`。最后均到达 `reboot: Power down`，QEMU 退出码 0。磁盘为一次性副本，不复用于下一轮。

## 复现与清理

在远端运行下列命令可复现 FAT32 方案。脚本也会先执行指定工具。增加 `--all` 可按顺序重放 4 轮，包括早期失败。每次输出到新的 `out/replay.XXXXXX/`，其中 `fat32/` 保存最终一轮的原文。运行期间需要回环端口 18057 可用，且工作目录中没有已有的 `_work`。

```bash
ssh -o BatchMode=yes Tsinghua
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B15-07
bash out/commands.sh
```

[commands.sh](commands.sh) 汇总实际命令并为重放增加新输出目录和退出清理。脚本已通过 bash 语法和 ShellCheck 检查。本次分阶段执行各条命令，未再整体重放。可在任务目录执行 `python out/verify_run.py out` 重新核对现有记录，无需启动 QEMU。

本任务每次只运行一台 VM。已用 `pgrep -a qemu-system` 确认任务路径无残留，仅保留其他任务的 PID 和进程名，未操作其他 VM。已核对 18057 不再监听、删除 `_work/` 并复验样本哈希，见 [cleanup.log](cleanup.log)。
