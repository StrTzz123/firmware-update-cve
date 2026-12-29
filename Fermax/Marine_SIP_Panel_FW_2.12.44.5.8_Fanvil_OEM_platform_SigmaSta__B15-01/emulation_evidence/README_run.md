# B15-01 固件 QEMU 启动记录

2026-12-28，Tsinghua 远端 Linux。样本为 Fermax SIP Panel 3919，版本 2.12.44.5.8。以下路径相对 `~/lab_runs/B15-01/out/`。

**常规管理登录页和维护升级页均可访问，需要不同的启动方式。** 常规管理页由原厂 `I10V` 提供，维护页由 BusyBox httpd 提供。原厂脚本直接启动时，主程序在音频初始化阶段退出。适配运行保留原厂可执行文件，使用通用内核和部分模拟的外围环境。未登录、未上传、未写入闪存、未调用升级或重启接口。不能据此判断真实设备的升级、音视频和 SIP 通话是否正常。

## 结果与证据

所有主机端口都指清华服务器的 `127.0.0.1`，仅在相应 VM 存活期间有效。端口由每次运行动态分配。`ss` 记录主机转发，`netstat` 记录客机实际监听，两者需分开看。

| 轮次 | 服务器端口 → 客机端口 | 实测结果 | 主要证据 |
|---|---|---|---|
| 指定探测工具 | 57243 → 80 | `ReachOK`，24.145 秒，`GET /` 返回 HTTP/1.0 200，正文 85 字节 | `boot.log`、`boot.json`、`boot.exit` |
| 同工具复跑并采集 | 54821 → 80 | `ReachOK`，17.656 秒，`165/httpd` 仅监听 TCP 80 | `observed.json`、`console.log`、`netstat.txt`、`host_ss.txt`、`probes.txt`、`http/` |
| 三分区，原厂启动脚本 | 无客机监听 | `rcS` 完成，`I10V` 在 `MI_AI_SetVqeVolume` 断言退出 | `stock/console.log`、`stock/netstat.txt` |
| 最小音频适配 | 无客机监听 | 仅替代上一个音量调用，接着在 `MI_AI_DisableChn` 断言退出 | `normal/console.log` |
| 维护按键模拟 | 44339 → 8080 | `119/httpd` 监听 8080，六个只读 GET 全部为 200 | `maintenance/netstat.txt`、`maintenance/8080_probes.txt` |
| 禁用音频，网卡改名 | 54937 → 80 | `118/I10V` 已监听，但 `br0` 缺 IPv4，curl 8 秒超时，退出码 28 | `noaudio/console.log`、`noaudio/80_probes.txt` |
| 常规模式，恢复 IPv4 | 41087 → 80 | `117/I10V` 提供 Rapid Logic/1.1 登录页，另绑定 UDP 5060、8002 | `managed/console.log`、`managed/netstat.txt`、`managed/80_probes.txt` |

`emu_boot_probe.py` 会在退出前关闭 VM。第一轮使用用户指定的原始命令，第二轮 `observe.py` 在独立 Python 进程内复制串口字节并在关机前额外采集信息。项目源文件未改动。复跑串口可见 `(cd /webroot 2>/dev/null; /usr/sbin/httpd)`，`/usr/sbin/httpd` 是指向 BusyBox 的链接。首轮还配置了 55983 → 443 和 60303 → 8080，不能据此认定客机有 HTTPS 或 8080 服务。复跑也仅在客机看到 80。各轮直接启动的 `argv.txt`、`forwards.json`、`host_ss.txt` 均保存了当次转发信息。

## 页面检查

- **常规模式**。`managed/80_http/root.http` 是带头部和分块编码的原始响应，标题为 `Login`。`managed/assets_probes.txt` 记录该页引用的 `/style.css`、`/comm.js`、`/xmlUtil.js` 和 `/cookieUtil.js`，四项均为 200。只读验证限于登录页及资源，未提交凭据。UDP 两个端口只确认了绑定进程，未发协议请求。客机未观察到 TCP 443 监听。
- **维护模式**。`/` 通过 HTML meta refresh 指向 `/html/top.html`。另外读取了 `/html/navi_gen.html`、`/cgi-bin/webconfig?page=status`、`/cgi-bin/webconfig?page=upgrade` 和 `/html/upgrade.html`。两个 CGI 响应均为 5605 字节且完全相同，正文含升级表单和未替换的模板变量。无法由这些 200 推断状态信息或升级后端正常。启动脚本同时请求运行 `post`，串口出现 `fopen: No such file or directory`，采样时没有看到驻留的 `post` 进程，未能判定具体缺少哪个文件。
- 每份 `*probes.txt` 包含 curl 命令、响应、错误和退出码。对应 `*http/` 目录保留未拼接的标准输出 `*.http` 和标准错误 `*.stderr`，原始响应可能带临时 Cookie，目录限制为当前用户访问。`verification.txt` 汇总状态、长度、哈希和关键进程记录。

## 解包与启动方式

`sample.fw` 的 SHA-256 为 `726fa913f89a089f4fc62b804fa9d5cb7fa169bd5150db637580e8002156c348`。外层是 ZIP。以下偏移从 ZIP 内的 `.z` 文件起算。`layout.txt` 保存 7z、binwalk、SquashFS 元数据及文件列表、ELF 头、动态依赖和启动脚本原文。`unpack.log` 中三次 unsquashfs 均退出 0。

| 十进制偏移 | 内容 | 用途 |
|---:|---|---|
| 372 | ARM Linux uImage，装入和入口地址 0x20008000 | 板级内核，未用于本次 virt 运行 |
| 2255056 | SquashFS，695 个 inode | 根文件系统，含 BusyBox、原厂 init、维护 Web 资源 |
| 9504976 | SquashFS，71 个 inode | `/customer`，含 `bin/I10V`、应用库、默认配置、`demo.sh` |
| 14043344 | SquashFS，246 个 inode | `/config`，含 `mmiset/romfs`、板卡参数、4.9.84 内核模块 |

主程序为 ELF32 小端 ARMv7，EABI5，hard-float，动态加载器为 `/lib/ld-uClibc.so.0`。QEMU 10.2.1 采用 `virt,highmem=off`、Cortex-A15、512 MiB 内存和服务器已有 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`。详见 `environment.txt`。

直接启动使用 `build_ramfs.py` 将三个目录按原挂载点组装为一次性 newc initramfs。`init.sh` 准备 devtmpfs、virtio 网卡和随机数设备，再 exec 原厂 `/sbin/init`，通过 `/etc/inittab` 依次运行 `rcS`、`sigmastar_init.sh` 和 `/customer/demo.sh`。串口为 ttyAMA0，`report.sh` 通过原厂串口 shell 采集接口、进程、监听和内核日志。各轮目录中 `console.log` 保留完整串口，`kernel.log`、`ps.txt`、`netstat.txt` 为对应片段，`later.txt` 为第二次采样，`run.log` 和 `qemu.stderr` 为宿主侧记录。直接启动一律使用 `restrict=on` 的用户态网络，不挂载宿主文件系统或真实闪存。

## 故障定位与适配边界

1. **原厂启动**。`stock/console.log` 中先出现 `mount: mounting ubi0 on /userdata failed: No such device` 和 `Can't open /dev/mtd8: No such file or directory`。`printctrl` 无法读出分区表，MTD 挂载失败。预先装入内存的目录仍然可读，所以后续脚本继续运行。板载模块的版本信息为 `4.9.84 preempt mod_unload ARMv7 thumb2 p2v8`，与 `6.1.0-50-armmp` 不匹配。`brctl: bridge br0: Package not installed` 也说明客机没有可用的网桥模块。主程序实际运行后报 `[ai] failed to open /dev/mi/ai!(No such file or directory)`，随后出现以下断言，采样时已无 `I10V`。

   `./I10V: ai_api.c: 9015: MI_AI_SetVqeVolume: Assertion ` 之后的条件为 `(AiChn < _gastAiDevInfoUsr[AiDevId].stDevAttr.u32ChnCnt)`。完整原文在串口日志。仅让这个调用返回设备不可用后，`normal/console.log` 出现第二处 `ai_api.c: 6628: MI_AI_DisableChn: Assertion`。单个音量调用的适配不足以保持进程运行。

2. **外围环境**。`adapt.py` 为派生镜像生成两份启动脚本，差异见各轮的 `changes.diff`。省略无法工作的板载模块与闪存挂载，`/userdata` 使用临时 tmpfs，建立配置、数据库和音频目录。维护模式在副本中把 `postdetect` 置 1 来模拟开机按键，继续使用原厂维护分支。`normal` 和 `maintenance` 中 BusyBox 报 `ip: applet not found`，因此网络脚本回退到 `eth0`。维护模式没有加载音频适配库。

3. **常规应用**。`noaudio` 和 `managed` 两轮使用逐字节相同的 initramfs。`rename_nic.go` 将 virtio 接口命名为 `br0`，没有实际桥接。`noaudio.c` 只对 `I10V` 的 SigmaStar 音频输入输出接口报告不可用，收发调用带短暂等待。未替换 Web 服务、登录逻辑或升级处理程序。`noaudio/console.log` 中 `br0` 已 UP 但没有 IPv4。客机已绑定 TCP 80，主机请求却报 `curl: (28) Operation timed out after 8002 milliseconds with 0 bytes received`。在 `managed` 一轮，`rcS` 结束约 22 秒后执行 `ifconfig br0 192.168.1.179 netmask 255.255.255.0 up`，与原厂脚本的静态地址一致。前后状态见 `IP_BEFORE`、`IP_AFTER`。

4. **稳定性和剩余限制**。`managed/console.log` 中系统运行到 28.50、109.20 与 111.27 秒时，`callManager` 均为 PID 117，TCP 80、UDP 5060 和 8002 保持绑定。跨过 `daemon.sh` 的首个 90 秒检查周期后再次 GET，`managed/repeat_probes.txt` 仍为 HTTP/1.1 200 和 Login，原始响应两次均为 19309 字节。113.37 秒时主动关机。这是一段短时观察。仍可见 `ota_GetCtrlBlock failed`、GPIO、视频设备和 ISP 参数错误，例如 `ooooops,SDK & iqbinfile major version is not match.`。没有验证真实闪存分区、掉电持久化、设备按键、音视频或升级后重启。

## 复跑与清理

在本次服务器环境中按以下命令顺序复跑全部轮次。脚本会重新生成同名日志、动态选择端口，要求 `_work` 尚不存在。本文的 PID、端口、时间和哈希记录本次运行，复跑后请以新输出为准。`out/` 下的 Python、Go、C、shell 源文件是复跑所需的辅助程序。脚本各阶段已逐步执行，并经过 Bash 语法检查。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-01/out/commands.sh'
```

只在本任务目录内创建运行文件。虚拟机串行运行，工具轮由其自身关闭，直接启动轮通过串口关机，父进程等待 QEMU 退出。共享服务器的其他实验也会启动 QEMU，`pgrep -a qemu-system` 结果仅保留命令行含本实验路径的行。`qemu_final.txt` 为空代表本次 VM 无残留。`cleanup.txt` 记录清理和原始样本校验。所有运行时转发已随虚拟机关闭。
