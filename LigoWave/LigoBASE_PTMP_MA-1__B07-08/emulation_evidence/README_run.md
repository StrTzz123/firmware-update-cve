# B07-08 固件全系统仿真记录

**能启动到原厂精简配置，经过内存适配可以加载 Web 首页。** 固件常规配置初始化失败。未验证登录后的界面、升级提交、写入闪存、重启或回滚。

本次在 Tsinghua 的 `~/lab_runs/B07-08/` 执行。主记录从 2026-12-29 02:13:21 开始，服务器时区为 UTC+8，`run.json` 使用 UTC。以下路径均相对 `out/`。顶层 `boot.json` 和 `boot.log` 对应指定工具，`console.log`、`run.json`、`probes.txt` 和 `netstat.txt` 对应本次成功提供页面的 `recheck/web/`。

## 结果与证据

| 按实际顺序 | 观测 | 记录 |
|---|---|---|
| 自动工具 | 36.137 秒，`BootFail`，`ok=false`。本地 40211 转至 80，`GET /` 收到 HTTP/1.0 404，含头 231 字节，正文 124 字节。另配置了 45417 → 443、33617 → 8080，未用它们测试服务。 | `boot.json`、`boot.log`、`boot.exit` |
| 通用内核基线 | Linux 6.1.0-50-armmp 启动原厂 `/linuxrc`，PID 1 为 init，观察到 launchd。配置全部失败，最终只见 lo 和 TCP 22、23、7777。对 40445 → 80、36813 → 443 的 curl 均超时，退出码 28。 | `recheck/baseline/` |
| 自带 uImage | `/boot/uImage` 标识 Linux 3.2.36。QEMU virt 运行 20 秒，串口 0 字节，未见用户态就绪标记。 | `recheck/native/` |
| 通用内核加 Web 适配 | `mini` 成功，init、launchd、eth0 均出现。按固件默认 HTTP 配置启动 Web，服务返回首页和静态资源。 | `recheck/web/` |
| 自带 zImage | 去掉内核的 64 字节 uImage 头再试一次，20 秒仍无串口输出。 | `recheck/zimage/` |

两次自带内核的 stderr 只有实验结束时的 SIGTERM。`version` 含 `armada`，本机 QEMU 没有列出相应 Armada 机型。板级设备和串口映射差异可能影响早期启动，仅凭串口静默无法定位卡点。没有把宿主机的转发监听或 QEMU 退出码 0 当作系统启动成功的证据。

## 样本与构建

- `sample.fw` 长 14,811,200 字节，uImage 名为 `PTMP.MA-1.v7.55-1.47069`。SHA-256 为 `9572304dd37a7a573a443b481253095c25fd29f797511441a44174067879a2ab`。
- binwalk 在偏移 64 发现 UBI。PEB 为 131072 字节，仅见一个 rootfs 卷。通过 ubi-reader 0.8.16 提取至 `_work/recheck/extracted/1411711966/rootfs`。只恢复普通读写执行位，未在宿主恢复属主或特殊权限。`layout.txt` 包含 888 个目录树条目（含根目录）、链接目标、skin.tar 清单、file 和 readelf 输出。
- BusyBox、utilbox、Lua、Dropbear 是 32 位小端 ARM EABI5，CPU 属性为 ARMv7-A，使用 uClibc。`/usr/sbin/httpd` 是 BusyBox 链接，`launchd` 和 `fwupdate` 指向 utilbox。`wsxavante` 指向来宾绝对路径 `/usr/share/lua/wsxavante.lua`，其 Lua 5.2 字节码在解包目录内存在。宿主 file 显示该绝对链接断开反映的是宿主路径解析结果。
- QEMU 10.2.1，`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 384 -accel tcg`。通用内核和四个网卡依赖模块来自 `~/datasets/kernels/arm_virt/`。由 `recheck/mkinitrd.py` 把原厂用户态、设备节点、模块和观察脚本打包成内存中的根文件系统。`/lab/init` 加载 virtio 后执行 `exec /linuxrc`，再由固件运行 `/sbin/init`、`rc.sysinit` 和 `launchd`。
- `recheck/environment.txt` 保存版本、模块、校验值和启动入口。`recheck/kernel-binwalk.txt` 记录内核封装。自建 VM 使用 `restrict=on`，仅转发 80 和 443 至服务器 127.0.0.1 的动态端口。每个子目录的 `qemu-command.txt` 是实际参数，`host-ss.txt` 是本机监听快照，`run.json` 是时间、PID、转发和 curl 状态。

## 失败原因和适配范围

指定工具选中 BusyBox httpd。其就绪判定原文为 `HTTP 404 is not an accepted readiness status`。脚本即使判为 BootFail 也可能正常退出，判断结果应读 JSON。实际提供设备界面的进程为 Lua/Xavante。

基线使用原厂脚本，未启用 Lua 适配或手动启动 Web。通用内核配置 `CONFIG_BINFMT_MISC=m`，现有模块集没有该模块。原厂注册 Lua 的步骤失败，随后 shell 将字节码当作脚本处理。`recheck/baseline/console.log` 第 270、285、375 行保留了原文。

```text
/sbin/system_boot: line 16: syntax error: unexpected word (expecting ")")
/usr/share/lua/scenario.lua: line 1: syntax error: unterminated quoted string
[   30.992399] system_start: failed with all configurations, giving up...
```

Web 轮在来宾 RAM 中给 initial、scenario、wsxavante 的字节码加了调用固件 `/usr/bin/lua` 的启动脚本，并把 virtio 依赖加入卸载排除表。没有修改样本，未提供设备许可证、EEPROM 或虚构的产品信息。通用板上缺少 MTD、UBI 配置卷和无线校准数据。`console.log` 第 209–264 行和 322 行包含以下原文。

```text
mount: mounting none on /proc/sys/fs/binfmt_misc failed: No such device
libmtd: error!: cannot open "/dev/mtd4"
mount: mounting /dev/ubi1_0 on /var/cfg failed: No such device
mount: mounting /dev/ubi1_1 on /data failed: No such device
AR9300 eeprom not found.
* Product default configuration is missing *
*            Licence is missing            *
/usr/bin/lua: sysroot/usr/share/lua/initial.lua:121: attempt to index field 'product' (a nil value)
/usr/bin/lua: sysroot/usr/share/lua/luaconf/utils.lua:230: attempt to index local 'product' (a nil value)
[   27.468409] system_start: 'mini' configuration was applied successfuly
```

file、active、backup、default 四档均失败，`/etc/wxee.json` 未生成。约 27.5 秒后原厂回退到 mini，`eth0` 地址为 `192.168.2.66/24`，默认网关为 `192.168.2.1`。`console.log` 第 433–441 行可见此时尚无 Web 监听。观察脚本随后拉起 lo、确认 eth0 配置，调用固件 `luaconf.services.http.start`，使用 `/usr/lib/default.json` 内的 HTTP 参数。该步骤生成 `/etc/http/web-plain.json`、`web-ssl.json` 和 `/tmp/www/active`，启动原厂 wsxavante。第 506、547–559 行可将 Lua 进程和端口对应。`LAB READY` 只表示观察脚本完成抓取。

## Web 和端口

| 来宾 TCP | 进程 | 本轮服务器回环端口 | 观测 |
|---|---|---|---|
| 22 | dropbear | 未转发 | 仅记录监听 |
| 23 | telnetd | 未转发 | netstat 显示 `:::23` |
| 7777 | factoryd | 未转发 | 仅记录监听 |
| 80 | lua / wsxavante | 38311 | HTTP/1.1，Server 为 `Xavante 2.2.0 embeded` |
| 443 | lua / wsxavante | 50797 | curl 8.18.0、OpenSSL 3.5.5 握手失败，未收到 HTTP 响应 |

- `GET /` 返回 302 和 `Location: index.html?h=303ecf33`。`GET /index.html?h=303ecf33` 和 `GET /index.html` 均返回 200，正文 1434 字节。
- `/ptmp-master.js`、`/styles/bootstrap.min.css`、`/styles/ui_style.css` 均为 200。上述五个 200 响应的正文逐字节匹配固件 `/usr/www/skin.tar` 相应文件，见 `asset-check.tsv`。未运行浏览器中的脚本或验证后端业务。
- HTTPS 对根路径和首页均报 `curl: (35) TLS connect error: error:0A000102:SSL routines::unsupported protocol`。没有据此推断具体 TLS 版本。
- `probes.txt` 含 curl 命令、状态、错误和退出码。大文件只在汇总里列头，完整 curl 输出逐份存于 `curl-*.raw`。`recheck/web/netstat-vendor.txt` 与 `netstat.txt` 分别对应调用 Web 初始化前后。串口为原始字节，可能含 CR、颜色控制符和基线 Lua 字节码片段。

## 复跑与清理

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B07-08 && bash out/commands.sh'
```

如只需复现界面加载，可用 `bash out/commands.sh --web-only`。脚本设置指定 PATH，切换至 `~/IotAgentQemu` 运行自动工具，使用独立临时目录和只读宿主挂载，按顺序运行各个 VM。Web 单项模式跳过自动工具和对照轮。新结果写到 `out/replay-时间戳-随机串/`，端口每次重新分配。旧记录 `out/baseline/`、`out/lua/`、`out/web/` 保留，旧版顶层布局和自动工具输出备份在 `recheck/previous/`，本报告只引用本次数据。

已从空工作目录实际复跑 `--web-only`，见 `replay-20261228T182030Z-E64BJL/`。本机端口为 48427 → 80、44479 → 443。302、五个 200 的正文比对和两次 TLS 错误均复现，`cleanup.txt` 记录退出码 0。各完整对照轮在本次主记录中分别执行，未再用打包后的脚本重复全部对照轮。

最后检查见 `cleanup.txt`，含样本校验、工作目录状态和按本任务过滤的 `pgrep -a qemu-system` 结果。本任务启动的 VM 已全部退出，所有列出的宿主端口仅在对应轮次内有效。未停止服务器其他任务的 VM。
