# GS1900-10HP 固件在 Tsinghua 上的 QEMU 启动记录

2026-12-28，服务器时间 UTC+8。工作目录为 `~/lab_runs/B03-08/`。样本为 Zyxel GS1900-10HP 发布包，主镜像文件名含 `10HPv2-V2.90(AAZI.4)`。全程经 `ssh -o BatchMode=yes Tsinghua` 在远程 Linux 服务器执行。

**部分启动成功。** 在 QEMU Malta 上，替代内核运行了固件原有的 BusyBox init、`/etc/rc` 和串口 shell。单独启动原厂 `/bin/boa -c /etc` 后，首页和浏览器会自动进入的登录页均返回 HTTP 200。交换芯片驱动、持久化配置和厂商管理初始化没有正常工作。未登录、未上传固件，也未验证升级流程。

## 最终一轮的观测

`stock` 表示沿用原始启动脚本和厂商程序。内核、网卡及最早期的启动辅助程序由实验提供。最后一次转发为 `127.0.0.1:50675 → 192.168.1.254:80`，已随虚拟机退出而关闭。QEMU 使用 `restrict=on`，手工启动的三轮都只向服务器回环地址转发 HTTP。

| 来宾机监听 | 进程 | 启动时点及证据 |
|---|---|---|
| `[::]:22`、`[::]:23` | `inetd`，PID 159 | 原始 rc 启动后即有监听。配置分别为 SSH、Telnet。未转发这两个端口，也未测试握手或登录。 |
| `[::]:80` | `boa`，PID 234 | 首次采样时没有监听，手工拉起后出现。HTTP 响应标识为 `Hydra/0.1.8`，IPv4 转发实测可用。 |

- `eth0` 为 PCnet，地址 `192.168.1.254/24`，`lo` 为 `127.0.0.1/8`。启动后约 11、17、28 秒分别采样。PID 1 为 `init`，还观察到 `polld`、`timed`、`ksid` 和 `/bin/sh`。这些采样未见 443 监听。
- 固件执行 `/bin/busybox netstat -lntup` 返回 `netstat: applet not found`。因此保存了来宾机的 `/proc/net/{tcp,tcp6,udp,udp6}` 原文，并用 `/proc/<pid>/fd` 的 socket inode 标注进程。见 `guest.stock.txt` 第 67–97、124、199–201、282–284 行。`ss-*.stock.txt` 是宿主机的 `ss -lntp` 输出，只能说明 QEMU 在回环地址转发。两类记录汇集在 `netstat.txt`。
- `curl` 直连服务器本机转发端口，请求头为 `Host: 192.168.1.254` 和 `Connection: close`。未使用代理。响应字节数含 HTTP 头。原始 stdout 和 stderr 分开保存在 `curl-*.out` 与 `curl-*.err`，空文件表示该流没有内容。`probes.txt` 依次汇集命令、退出码和两个原始流。

| 顺序 | 请求 | HTTP 结果与内容 | 原始响应 |
|---|---|---|---|
| 1 | `GET /` | 200，787 字节。正文 222 字节，逐字节等于固件的 `/sqfs/home/web/index.html` | `curl-probe.stock.out` |
| 2 | `GET /cgi-bin/dispatcher.cgi?cmd=0` | 200，5162 字节。按首页 JavaScript 给出的地址读取，返回含用户名和密码输入控件的登录页 | `curl-landing.stock.out` |
| 3 | `GET /` | 200，787 字节。正文再次与原文件一致 | `curl-final.stock.out` |

## 启动过程与故障

| 轮次 | QEMU PID | 回环转发到 80 的端口 | 结果 |
|---|---:|---:|---|
| 指定工具 | 3664869 | 36157 | 工具启动阶段异常退出，未发送指定 GET。实际参数见 `harness.argv`。 |
| `original` | 524185 | 47267 | 原始 rc 启动了 inetd。Boa 命令所带的 `-d` 要求参数，启动失败。两次 curl 退出码为 56，响应均为 0 字节。 |
| `compat` | 923865 | 43507 | 诊断用 rc 临时改用 tmpfs，跳过不匹配的厂商模块和原镜像挂载步骤。显式启动 Boa 时去掉 `-d`，两次首页请求返回 200。 |
| `stock` | 1376699 | 50675 | 去掉诊断版 rc 覆盖，恢复原厂 rc。保留早期网卡初始化和对 Boa 的单独启动。首页、登录页面及首页复测均成功。 |

1. 指定工具在 `~/IotAgentQemu` 下按 `--rootfs ... --probe "GET /" --json ...` 执行。通过工具支持的 `IOT_QEMU_MIPSEB` 指定临时启动器，用于限制网络、保留串口及 QEMU stderr。未修改工具和仓库。工具自动设置的其他转发不代表实际服务。串口连续出现三次 `sleep: not found`，随后出现 `Kernel panic - not syncing: Attempted to kill init!`。能确认工具生成的 PID 1 退出，现有记录不能单独归因于缺少 sleep。`boot.log` 保存异常全文，`boot.exit` 为 1，`console.harness.log` 第 140–148 行为最后一段串口。工具在写 JSON 前抛出异常，未返回 outcome、host_port 或响应。**当前 boot.json 由 report.py 根据原始记录生成，顶层 PartialBoot 和 host_port 描述手工复测，harness.outcome 为 null。**
2. 手工启动使用 `qemu-system-mips` 10.2.1、Malta、24Kf、TCG、1 vCPU、256 MiB，内核为 `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`。本机该 QEMU 的机器列表只有 malta 和 none。原始 CPIO 保留设备节点和启动程序，在其后附加展开的文件树、匹配内核的 mii/pcnet32 驱动和静态 MIPS 辅助程序。`rdinit=/lab/early` 挂载 proc/sysfs，装网卡、设地址，再以 exec 将 PID 1 交给 `/sbin/init`。第二串口记录独立采样。未修改厂商 ELF 或 CGI。
3. 原厂 rc 的 `mountfs` 重复挂载 proc 并尝试 loop 挂载两个镜像，报错原文见 `console.stock.log` 第 151–155 行。通过预展开目录，原厂绝对软链仍可找到程序、库和网页。来宾机没有 `/proc/mtd`，`/dev/mtdblock3`、`/dev/mtdblock4` 挂载均报 `No such device`。16 个驱动出现版本不符，含 rtcore、rtk、board、ski 等。模块要求 Linux 2.6.19 MIPS32_R1，Malta 为 4.19.0-21-4kc-malta MIPS32_R2。未强制加载。
4. 原始启动有 `SIGSEGV` 和 `ksi_core_init():505 - debug(sendmsg error)`。诊断轮保留较高内核日志级别，明确记录 `initd` 和 `cli` 在 `libsal.so.0.0` 中触发 SIGSEGV，见 `console.compat.log` 第 151–161 行。诊断脚本差异见 `rc.diff`。驱动和 MTD 缺失是已确认的平台差异，日志无法证明哪一项直接导致崩溃。用空 tmpfs 代替持久存储也未恢复这两个程序。Web 入口可以单独运行，依赖板级状态的功能仍需对应环境验证。
5. 第一次手动启动 Boa 时的原文为 `/bin/boa: option requires an argument -- d`，curl 报 `curl: (56) Recv failure: Connection reset by peer`。详见 `guest.original.txt` 和 `curl-*.original.err`。后两轮使用 `/bin/boa -c /etc`，父进程返回后以子进程监听和实际响应判断成功。

## 解包与核验

- `sample.fw` 为 ZIP。唯一的 BIX 文件含 64 字节头，从 `0x40` 开始为 gzip。直接解压曾报 `gzip: stdin: decompression OK, trailing garbage ignored`。按 gzip 流结束位置分离末尾 545 字节版本文本，得到 7,687,970 字节内核映像。其 `0x28A000` 处的 gzip 展开为 5,638,656 字节 newc CPIO。
- CPIO 有 276 条记录。宿主机解包时去掉路径开头的斜线，去掉软链目标末尾的 NUL，跳过 81 个特殊文件。原始 CPIO 原封不动用于来宾机。`sqfs.img` 与 `modsqfs.img` 为大端 SquashFS 3.1。仅对副本将 `qshs` 文件头改为 `sqsh`。标准解压器报 `gzip uncompress failed with error code -3`，因此仅对两次 unsquashfs 调用加载支持 LZMA-alone 与 zlib 的解压适配库。得到 382 个普通应用/资源文件、2 个软链和 17 个模块文件。见 `squash.log`。
- `layout.txt` 含 ZIP、BIX、内核扫描、CPIO 目录、展开树、启动脚本、`file` 和 `readelf -h` 输出。BusyBox、initd、Boa 和 dispatcher.cgi 均为 ELF32 大端 MIPS32 o32，动态加载器为 `/lib/ld-uClibc.so.0`。`environment.txt` 记录内核、模块、工具版本及校验值。

## 复现和清理

在本机调用下列命令。实验只在远端指定目录内写文件。脚本要求原始样本哈希匹配且 `_work/` 不存在。每次重跑会在 `out/replay-*` 生成独立记录，转发端口动态选择。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-08/out/commands.sh'
```

`commands.sh` 连同 `early.go`、`malta.py`、`report.py` 负责重建和顺序运行。`qemu.*.sh` 是当时实际命令的快照，所指临时镜像已删除。`console.log` 为最终轮主串口的原样副本。各轮 `console.*.log`、`guest.*.txt`、`qemu.*.stderr` 与 `run.*.json` 分别保留主串口、第二串口、QEMU 报错和时间/请求记录。结束时 SIGTERM 由管理脚本发出。原始文件没有经过人工改写。`repro-check.txt` 记录脚本检查、二次解包比对和镜像压缩校验。

本次 VM 逐一启动并关闭。`pgrep -a qemu-system` 按工作目录和本次 PID 核查均为零匹配。服务器另有无关 QEMU，均未操作。最后转发端口已释放，`_work/` 已删除。见 `process-check.txt`、`cleanup.txt`。样本前后 SHA-256 一致，为 `15d276515977f950aeef5b0c6b89a25000624dc40ca58e4d60b37e2e7d1b1b4e`。
