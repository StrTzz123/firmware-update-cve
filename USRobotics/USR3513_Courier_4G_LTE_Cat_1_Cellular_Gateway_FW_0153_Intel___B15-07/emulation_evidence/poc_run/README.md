# B15-07 PoC 仿真证据（全系统 QEMU，2026-12-28 16:53-17:12 UTC）

本目录是 CVE 报告 `## Emulation Verification` 一节所引用的原始证据（按文件精简，内容未改动）。
上一级目录（`../README_run.md`、`../fat32/`）是 Codex 更早的"仅启动 + `GET /` → 401"记录；
本目录补充了默认凭据登录、构造固件上传、厂商升级器落盘、重启后首次启动的完整链路。
复现脚本：`poc/emu/reproduce.sh`（单条命令）；各步骤说明见 `poc/README.md`。

## 怎么跑的

- 环境：QEMU 10.2.1 `qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 1024 -smp 1 -no-reboot`，
  直接加载厂商 `bzImage`（Linux 3.14.28-ltsi-yocto-standard，i686）和厂商 initramfs（末尾追加了
  `/init-lab` 与一个只做观测的临时 systemd 单元），根文件系统是 SD 卡镜像上的厂商
  `image-lspeed-quark.ext3`。SD 卡 = `sdhci-pci` + 用 `make_sd.py` 从 ZIP 的 5 个文件生成的 2 GiB
  FAT32 镜像；网卡 = `usb-net` 接入厂商脚本创建的 `br0`（192.168.10.250），
  `hostfwd=tcp:127.0.0.1:18057-192.168.10.250:80`，`restrict=on`。
- 仿真设备只通过 127.0.0.1:18057 的 HTTP 端口接收 PoC，与局域网客户端无异；观测单元只读配置、
  把升级日志镜像到 kmsg，不修改任何固件脚本或二进制。
- 指定的 `emu_boot_probe.py` 对 x86 返回 `UnsupportedArch`（见 `../boot.json`），因此直接驱动 QEMU。

## 文件

| 文件 | 来源 |
|---|---|
| `build_poc_fw.txt` | `build_poc_fw.py` 输出：debugfs 写入单元前后的 inode、各成员与厂商包的哈希对比 |
| `stage1_http_poc.txt` | `poc_upload.py` 的实际输出（三次登录请求 + 上传） |
| `stage1_console_excerpt.txt` | 来宾串口日志的关键行（systemd 单元变化、观测单元镜像的 `/var/volatile/lte57xfw.zip` 大小与 `upgradefw.log` 末行、重启） |
| `stage1_upgradefw.log` | 厂商 `writefw.sh` 写在 SD 卡上的日志，QEMU 退出后用 7z 从镜像中读出（含 dosfsck 输出） |
| `stage1_sd_sha256.txt` | 重启后从 SD 镜像读回的各固件文件 SHA-256（`7z x -so … \| sha256sum`） |
| `stage1_grub_after_update.conf` | 升级后的 `boot/grub/grub.conf` |
| `stage1_pre_attack/` | 攻击前来宾里的 `/etc/lighttpd.d/.syspasswd`、`lighttpd_auth.conf`、`nvram.ini [System]`、`.back_password`、服务状态、监听端口、版本 |
| `stage2_console_excerpt.txt` | 更新后首次启动：systemd 启动植入单元的记录、`systemctl show` 结果、关机 |
| `stage2_first_boot/` | 植入单元写出的 `POC_MARKER.txt`、单元文件列表、根镜像哈希 |
| `stage2_sd_sha256.txt` | 第二次启动后从 SD 镜像读回的哈希（`tmp_fw/` 里仍是上传包的原样镜像） |
| `stage*_start.utc` / `stage*_end.utc` / `stage*_qemu.exit` | 每个阶段的起止时间与 QEMU 退出码（均为 0） |

## 时间线（来宾运行时间，阶段 1）

| 时刻 | 事件 |
|---|---|
| 36.9 s | `Reached target Multi-User System` |
| 50.3 s | lighttpd 监听 192.168.10.250:80 |
| 54.3 s | 观测窗口打开（攻击前快照已写入 SD 卡） |
| 16:55:20 GMT | PoC：无凭据 401、错误口令 401、`admin:password` 200；上传 62,614,158 字节用时 69.9 s，HTTP 200 |
| 154.8 s | upload.py:34 起的 `systemctl stop ...`（CGI 已在处理上传内容） |
| 158.6 s | `/var/volatile/lte57xfw.zip` 达到最终大小（与 `poc_fw.zip` 相同） |
| 159.7 s | `writefw.sh` 开始（停 ipstack 等） |
| 16:57:43 | 备份槽 `/media/realroot/bootp1` 的 "Upgraded ..." 行（见下文说明） |
| 16:59:33 | 主槽 `Upgraded image-lspeed-quark.ext3`，grub.conf 回到 `default 2` |
| 17:00:11-17:08:40 | `dosfsck -w -r -l -a -v -t /dev/mmcblk0p1`（TCG 下约 8.5 分钟） |
| 889.4 s | `reboot: Restarting system`，QEMU（`-no-reboot`）退出 |

重启后从 SD 镜像读回：`/media/realroot/image-lspeed-quark.ext3` = `76e1949f…ec393a`（= 构造的镜像，
厂商原镜像为 `d1108d97…a8c0`）；`bzImage`、initramfs、`modules-quark.tgz` 与厂商一致。

## 结果对照

| 静态结论 | 仿真结果 |
|---|---|
| 出厂默认 `admin`/`password` 可登录 Web 界面 | 401 / 401 / 200（运行时 `.syspasswd` 为 htpasswd 后端、DES-crypt 的 `password`） |
| `upload.py` 只检查成员名与声明大小 | 仅 ext3 不同的构造包被接受，HTTP 200 |
| 监视进程对任意 `/var/volatile/lte57xfw.zip` 触发安装 | 文件写完 1.1 s 后写入脚本启动，无需 `kill -USR1` |
| 覆盖启动文件并重启进入新 rootfs | SD 卡主槽哈希 = 构造镜像；下次启动植入单元以 root 运行（`Result=success ExecMainStatus=0`） |

## 需要说明的偏差与未覆盖项

1. 阶段 1 分两步完成：`run_vm.sh` 启动设备后，PoC 客户端是手动对同一台已启动的 VM 发起的。
   驱动脚本内的第一次调用因客户端重复发送 `Host` 头被 lighttpd 回 `400`（设备未受任何影响），
   修正客户端后重发即得到上述结果。
2. 备份槽：SD 卡按 ZIP 原始布局生成，没有 `/media/realroot/bootp1/` 目录；`writefw.sh` 不创建该目录
   也不检查 `cp` 返回值，所以日志里 4 行 "Upgraded" 是无条件回显，实际只有主槽被替换。
3. 未仿真 GRUB/EDKII（QEMU 直接加载内核与 initramfs；阶段 2 用的是从更新后的 SD 卡读回的文件，
   即 GRUB `default 2` 条目会加载的那两个文件）；PC 机型没有 Quark GPIO，`prepdevice`/`ipstack`/
   `gpiomanager` 等单元失败，与升级链路无关；走的是明文 80 端口（同一 lighttpd、同一认证与 CGI 配置）。
4. 植入单元的 `StandardOutput=kmsg` 在 systemd 216 下没有进入串口日志，所以其输出以写文件
   （`POC_MARKER.txt`）与 systemd 自身的 "Starting/Started" 记录为证。
5. SPI/EFI 胶囊链路、`runproc` 执行点、休眠的匿名 FTP 均未做动态验证。

## 单命令复跑（`rerun/`）

`bash poc/emu/reproduce.sh USR3513-0153-1640326108.zip <work> <evidence>` 于 2026-12-28 17:16:29-17:35:04 UTC
完整跑通（`reproduce_rc.txt` = 0），文件为该次运行的原始输出：阶段 1 `401 / 401 / 200`，上传 62,614,159 字节
用时 89.4 s 得到 `200`，SD 卡主槽 `image-lspeed-quark.ext3` 哈希 `3903ddf6…af130` 与该次 `build_poc_fw.txt`
构造的镜像一致，877 s 重启；阶段 2 植入单元 `Result=success ExecMainStatus=0`，
`POC_MARKER.txt` = `B15-07 POC MARKER: attacker-supplied firmware booted on Mon Dec 28 17:32:07 UTC 2026`。
每次构造的镜像哈希不同（debugfs 写入的 inode 时间戳），属预期现象。
