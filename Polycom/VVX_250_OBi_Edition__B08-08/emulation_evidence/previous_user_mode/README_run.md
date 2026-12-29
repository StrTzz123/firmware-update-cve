# B08-08 固件仿真记录

2026-12-28，Tsinghua 服务器时间（UTC+08:00）。探测脚本未识别出 Web 守护进程，在启动系统虚拟机前返回，未发送 `GET /`。随后只运行了一次用户态 `qemu-arm`。主程序退出码为 139，未产生标准输出或标准错误。此次未验证 HTTP 服务可用性。

## 样本与解包

- 原始文件为 `~/lab_runs/B08-08/sample.fw`，44,408,165 字节，运行前后 SHA-256 均为 `bf102ca89feab5b83aaf6808004aac7f93ceb0fc52850e2dadbd8ed1dda7f2fe`。
- `binwalk` 识别出 ARM Linux 内核和独立的 zlib 数据。直接执行 `7z l sample.fw` 报告 `There are data after the end of archive`。按偏移 17224、长度 10363166 提取 gzip，再从解压后的内核偏移 102048 处解开第二层 gzip，得到 CPIO。另一段从偏移 10380576 开始，zlib 解压后跳过 600 字节即为 UBIFS。用 `ubireader_extract_files` 解出应用树，按启动脚本放到根文件系统的 `/usr/local`。这两部分均不需要 `unsquashfs`。
- 初次解包时 `cpio` 无权创建设备节点。重新解包时排除了 89 个设备节点，在 `layout.txt` 末尾单列其原始记录。文件清单包含 2,975 个普通文件、286 个目录、355 个符号链接，统计时间在用户态运行环境准备之前。
- `S90spipguicore` 切换至 `/usr/local/root/obi` 并运行 `obi.sh`，后者第 220 行启动 `./obiapp &`。因此选用 `obiapp`，仅给解包副本增加所有者执行权限。其 `file` 结果为 `ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), dynamically linked, interpreter /lib/ld-linux.so.3, stripped`。完整 `readelf -h` 和依赖列表见 `layout.txt`。

## 命令与原始结果

通过 `ssh -o BatchMode=yes Tsinghua` 执行。以下为隔离环境中的核心命令。完整解包、环境变量、隔离、超时、重定向和退出检查见 `commands.sh`。

```bash
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/IotAgentQemu
~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-08/emu_boot_probe.py \
  --rootfs ~/lab_runs/B08-08/_work/rootfs --probe "GET /" \
  --json ~/lab_runs/B08-08/out/boot.json \
  > ~/lab_runs/B08-08/out/boot.log 2>&1
```

16:57:07，退出码 1。`boot.log` 保存完整合并输出。此脚本的提前返回分支只打印 JSON，未直接写入 `--json` 文件。经解析确认后将日志逐字节复制到 `boot.json`，两者均为 207 字节。

```json
{
 "rootfs": "/home/tangzhizhuo/lab_runs/B08-08/_work/rootfs",
 "arch": "armel",
 "libc": [
  "glibc"
 ],
 "bus_mode": "none",
 "web_daemon": "",
 "supported_by_substrate": true,
 "outcome": "NoWebDaemon"
}
```

16:57:50，在独立 PID、网络和 IPC 命名空间内执行下列命令。该环境的 `/` 对应服务器的 `_work/rootfs`。按 `etc/init.d/rcS` 设置库路径，并按 `obi.sh` 创建应用、数据和共享库所需的部分链接。未直接运行整套设备初始化脚本。

```bash
cd /usr/local/root/obi
export LD_LIBRARY_PATH=/lib:/usr/lib:/usr/local/lib
/usr/bin/qemu-arm -L / /usr/local/root/obi/obiapp
```

`output.txt` 为实际合并输出，共 0 字节。`qemu.status.jsonl` 的末条记录为 `{ "exit-code": 139 }`，未触发 30 秒超时。139 通常对应 SIGSEGV。仅凭退出码无法判断具体原因，也无法确认程序已完成初始化。用户态运行未模拟设备专用硬件、内核驱动或配套服务。`NoWebDaemon` 仅表示探测脚本没有匹配到守护进程。

## 清理与复现

`run.status` 记录时间、退出码、样本校验和进程检查。本次隔离环境的子进程 PID 为 4124276，结束后该 PID 已消失，所属 PID 命名空间中没有可见的残留进程。其他任务的 QEMU 未作改动。已删除本次创建的 `_work/`，因此 JSON 中的根目录路径仅供追溯。

复现命令为 `ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-08/out/commands.sh'`。脚本会校验样本、拒绝接管已有的 `_work/`，并将重跑结果另存于 `out/replay.*`。若进入用户态分支，脚本会返回该次仿真的退出码。
