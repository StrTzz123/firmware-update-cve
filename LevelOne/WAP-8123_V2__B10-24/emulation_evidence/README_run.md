# B10-24 · WAP-8123 固件 QEMU 启动记录

**结论**　固件用户空间已运行到 `procd: - init complete -`。保留原始 `/sbin/init`、启动脚本、配置服务、lighttpd 和 CGI，使用 Debian Malta 内核、临时板卡数据和手工网卡地址。首页、两个登录页及首页信息查询均可访问。没有执行登录、上传、刷写、重启升级或持久化测试。

服务器为 SSH 别名 `Tsinghua`，主机名 `manakaao`。2026-12-29 04:59 至 05:08，时间以服务器 UTC+8 为准。来宾日志会受固件时区设置影响，启动顺序可按内核秒数和 `/proc/uptime` 对齐。所有轮次串行运行，QEMU 使用用户态隔离网络和回环转发。下表的宿主端口只在对应虚拟机运行期间有效。

## 各轮结果

| 轮次与证据 | 宿主 127.0.0.1 端口 | 结果 |
| --- | ---: | --- |
| 指定工具 `boot.json`、`boot.log`、`probe-console.log` | 50413 | `ReachOK`，29.412 秒。工具启动 ubusd 和 lighttpd，`GET /` 为 200，正文 3,288 字节，响应共 3,545 字节。 |
| 原生 init 基线 `system/` | 58133 | `S98configinit` 停留在板卡 MAC 初始化分支。只见 TCP 23、UDP 9000。无 TCP 80，curl 退出码 56。 |
| 预启动期提供 MAC `board/` | 40403 | 早期读到 MAC，但启动脚本执行时文件已不可见。仍停留在相同分支，curl 退出码 56。 |
| procd 完成早期初始化后提供 MAC `late/` | 60219 | 固件自行启动 configserver、lighttpd 等。4 次 HTTP 请求均返回 200。 |
| 从空工作目录复跑 `replay-20261229-050646-3540317/late/` | 41421 | `commands.sh --final-only` 复现原生 Web 启动和 4 个 HTTP 200。 |

首轮从 `~/IotAgentQemu` 调用原始 `emu_boot_probe.py`，命令保存在 `commands.sh`。通过 `IOT_QEMU_MIPSEB` 加了一层启动脚本，用于命名、设置 `restrict=on,ipv6=off` 和保存串口。工具还配置了 37043 → 443、46247 → 8080 的转发，这两条规则不能证明服务在监听。首轮工具的截断响应在 `boot.json`，完整 curl 输出取自后面的系统启动轮次。

## 文件与仿真设置

- 样本 `sample.fw` 为 12,502,077 字节 ZIP。SHA-256 为 `73b2cb5148c75b40d952a1883f17928c2dd2735081595afb022d7b9c0b579ebe`。仅解包到 `_work/`。
- 解出 `WAP-8123-V2-S-Build20230824175049-EN.ubin`。偏移 0 为 SquashFS 4.0，XZ，11,086,622 字节。偏移 `0xE30000` 为 MIPS OpenWrt Linux 4.4.60 uImage。SquashFS 元数据采用小端，用户程序采用大端 ELF32、MIPS32r2、o32、uClibc。见 `layout.txt` 的完整目录和十个主程序的 `file`、`readelf -h`，以及 `binwalk.txt`。
- `unsquashfs -s` 报 `xz: error reading stored compressor options from filesystem!`，仍读出超级块并返回 0。解包返回 2，唯一报错是普通用户不能创建 `dev/console`。两次解包均生成 1,196 个普通文件、101 个目录、234 个符号链接。保留 `unpack.log` 和 `unpack-original.log`。基线解包采用 umask 077，后续在私有工作目录内重新解包保留原权限。打包时直接在 newc 归档声明字符设备 5:1，宿主无需创建设备节点。
- 自建启动使用 `qemu-system-mips` 10.2.1、Malta、24Kf、单核 TCG、256 MiB、`~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta` 及其 mii、pcnet32 模块。使用内存根文件系统，未启动原厂 4.4.60 内核或模拟 QCA9563 主板。程序与内核校验值见 `environment.txt` 和 `boot-context.txt`。
- `guest-init.sh` 启动只在来宾内运行的观测脚本，再 `exec /sbin/init`。串口 0 写 `console.log`，串口 1 写 `observer.log`，包含进程、网卡、路由、`netstat -lntup`、`logread` 和 lighttpd 日志。各轮目录保存实际参数 `qemu.cmd`、`run.log`、`qemu.stderr` 和 `summary.json`。结束时的 signal 15 是宿主按计划终止 QEMU。

## 启动阻塞点及处理

1. Malta 缺少板载闪存。串口出现 `grep: /proc/mtd: No such file or directory`。原始配置脚本调用 `macmanage get`，异常时进入 `checkmac_agent` 分支，尚未执行到启动配置服务的部分。失败轮次的 `probes.txt` 为空，错误原文在 `probes.stderr`，为 `curl: (56) Recv failure: Connection reset by peer`。
2. 在来宾的 /dev 内存文件系统中提供 64 KiB 普通文件 `/dev/mtdblock5`，头部为实验网卡地址数据，余下补零。第一轮提供得太早，`board/observer.log` 第 16 行读到 MAC1，第 166 行又出现 `Error: open file /dev/mtdblock5 failed!`。挂载记录显示 /dev 在 preinit 和 procd 阶段发生变化。
3. 最终轮在约 18 秒后提供相同数据。脚本读到 MAC1 为 `52:54:00:10:24:01`，MAC2 仍为全零。约 57.30 秒时，`late/netstat-stock.txt` 已有 TCP 80。约 62.86 和 79.58 秒时端口仍在。`late/observer.log` 第 190 行确认未触发手工启动 Web 的后备分支，第 785 行记录 `procd: - init complete -`。
4. 固件期望有 br-lan 和 VLAN 子接口，Malta 只有 PCnet。观测脚本在记录初始监听后，把默认 LAN 地址 `192.168.188.253/24` 赋给 eth0，并启用回环。宿主只将 `127.0.0.1:60219` 转发到来宾 TCP 80。宿主监听原文见 `ss-host.txt`。

## 系统启动后的服务和 HTTP 响应

| 来宾绑定 | 进程 | 观测范围 |
| --- | --- | --- |
| 0.0.0.0:80 TCP | lighttpd/1.4.45 | 经回环转发执行 HTTP 请求 |
| [::]:23 TCP | telnetd | 仅记录来宾监听 |
| 0.0.0.0:12225 UDP | WTP | 仅记录来宾绑定 |
| 0.0.0.0:8090 UDP | pctools | 仅记录来宾绑定 |

失败轮次另有 `checkmac_agent` 绑定 UDP 9000，最终轮未见。还观察到 PID 1 procd、ubusd、logd、rpcd、netifd、hostapd、wpa_supplicant、configserver 和 WTPDOG。无线进程存在不能证明射频功能正常。

| 请求 | HTTP | 正文字节 | 原样文件 |
| --- | ---: | ---: | --- |
| GET / | 200 | 3,288 | `late/probes.txt` |
| POST /cgi-bin/sys_dev，首页只读信息查询 | 200 | 222 | `late/startup-info.txt` |
| GET /desktop/views/login/login.html | 200 | 8,884 | `late/login.txt` |
| GET /desktop/views/fit/login.html | 200 | 6,801 | `late/fit-login.txt` |

curl 使用 `-i --raw`，响应头与原始正文一并保存，标准错误单列。三份 HTML 与解包出的文件逐字节相同。信息查询按首页和 `common.js` 的原调用格式发送，JSON 返回 WAP-8123、QCA9563、硬件 V5.2、`WAP-8123-V2-S-Build20230824175049`、PSMODE 0。未提交任何凭据。顶层 `console.log`、`observer.log`、`netstat.txt`、`probes.txt`、`startup-info.txt` 和 `summary.json` 均来自 `late/`。

## 兼容性边界

启动完成标志覆盖固件用户空间。原厂 4.4.60 驱动与 4.19 Malta 平台存在差异。日志保留了 `insmod` 的 SIGSEGV、`mac_traffic_bridge: Unknown symbol nf_register_hook (err -2)`、`add bridge failed: Package not installed`、缺失 eth0.1、eth0.2 和 ath 接口等错误。lighttpd 也有配置项被忽略的警告。需要另行验证无线、交换、身份验证和真实 MTD 分区上的升级、持久化与恢复行为。此处仅确认首页资源及启动信息查询能工作。

## 在服务器上复跑

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-24/out/commands.sh --final-only'
```

去掉 `--final-only` 可顺序执行工具、基线、早期及延后提供板卡数据的各轮。脚本将日志写入新的 `out/replay-日期-时间-PID/`，自动选择本机空闲端口并退出。查看新目录的 `late/netstat-stock.txt`、`late/observer.log` 和 `late/summary.json` 判断原生启动和 HTTP 结果。脚本保留后备启动分支，若出现 `no native TCP 80` 则该轮使用了手工启动的 Web 服务。

清理仅处理本任务实例及 `_work/`。按工作路径和实例名过滤 `pgrep -a qemu-system`，避开同机其他实验。校验记录见 `cleanup.txt`、复跑目录中的 `cleanup.txt` 和 `verification.txt`。
