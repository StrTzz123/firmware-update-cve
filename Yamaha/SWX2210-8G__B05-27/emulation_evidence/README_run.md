# B05-27 固件 QEMU 仿真记录

2026-12-28 UTC · Tsinghua · `~/lab_runs/B05-27/`

**固件未启动。** 第一个阻塞点是无法从 `sample.fw` 提取可用的根文件系统。探测工具没有获得架构信息，QEMU 的直接加载试验也没有进入固件用户态。另一次独立对照试验证明通用内核和测试用的 PID 1 可以运行。

| 阶段 | 实测结果 | 原始记录 |
| --- | --- | --- |
| 解包 | 0 个文件，未获得固件主程序或其 ELF 头 | [layout.txt](layout.txt)、[extract.log](extract.log) |
| 指定探测工具 | 退出码 1，`UnsupportedArch`，`arch=unknown` | [boot.log](boot.log)、[boot.json](boot.json) |
| 原样本作为 initramfs | 解包失败，无法挂载根文件系统，内核 panic | [console.log](console.log) |
| 独立只读磁盘对照 | 测试 PID 1 正常执行，只有整盘 `vda`，正常关机 | [control-console.log](control-console.log) |
| Web 与升级兼容性 | 未进入测试阶段。没有分配 host_port、配置转发或发送 HTTP 请求 | [verification.txt](verification.txt) |

## 样本与解包

样本长度为 3,591,358 字节。运行前的 SHA-256 为 `a3807a9730bdc10383ac7f37ebaff5a044a3f9fff4d95cb2d27c26ecadc0f965`。校验记录见 [sample.sha256](sample.sha256) 和 [integrity.txt](integrity.txt)。

- `file -k` 返回 `data`。直接对原文件执行 `readelf -h` 得到 `Not an ELF file - it has the wrong magic bytes at the start`。没有固件 ELF 可供判断 CPU、位数或端序。[decoders.txt](decoders.txt) 保留了原始输出。
- Binwalk 的常规扫描、两字节及四字节交换扫描均没有命中。`binwalk -e` 返回 0，但输出目录为空。7-Zip 返回 2，报 `Can not open the file as archive`。unsquashfs 返回 1，报 `Can't find a valid SQUASHFS superblock on sample.fw`。
- [format.txt](format.txt) 记录全文件字节熵约 7.99993 bit/byte。前 8 KiB 的八个 1 KiB 块只有两种内容。按熵变化位置尝试从 0x2000 开始读取后，仍未识别出已知格式。单凭这些现象不能判定封装类型、是否加密或文件是否损坏。
- [compression.log](compression.log) 中 0x20ce7e 的 gzip 候选因 `unknown header flags set` 失败。常见 LZMA-alone 和 zlib 检查未获得可用内容。原始 DEFLATE 检查筛出 7 处输出至少 4 KiB 的偏移，6 处仅为未压缩块，另 1 处在未压缩块后还输出 73 字节。7 个结果均被 `file` 识别为 `data`，Binwalk 没有找到有效签名。详见 [offsets.log](offsets.log)、[candidates.log](candidates.log)。
- [block.log](block.log) 中 `partx` 报 `failed to read partition table`，blkid 未识别文件系统，UBI Reader 未找到起始偏移。`cpio -it` 返回 2，最后报 `cpio: premature end of file`。[cpio.raw](cpio.raw) 包含非文本字节，保留原样。

## 启动与串口

1. 在 `~/IotAgentQemu` 运行指定的 `emu_boot_probe.py`，用实际的 Binwalk 输出目录 `_work/extract` 作为 `--rootfs` 参数。目录为空，本次调用仅验证工具如何处理缺失的 rootfs。程序在创建 VM 前返回，`web_daemon` 为空，未输出 `host_port`、`readiness` 或 `probes`。`UnsupportedArch` 无法说明真实设备架构是否受支持。该分支在写入 `--json` 之前退出，因此将验证过的标准输出 [boot.log](boot.log) 逐字节复制为 [boot.json](boot.json)。参数帮助见 [probe-help.txt](probe-help.txt)。
2. 因没有原厂内核或 CPU 信息，手动使用服务器已有的 Debian ARM 6.1.0-50-armmp 内核作为格式测试环境。两次 QEMU 均使用 `virt`、Cortex-A15、TCG、单核、256 MiB、串口 ttyAMA0、`-nic none`，在前台依次执行，每次超时 60 秒。[kernel.txt](kernel.txt) 记录了内核校验值、启用的解压格式和 QEMU 版本。ARM 只代表测试环境。
3. 第一次用 `-initrd sample.fw` 直接交给内核解包，未指定备用根磁盘。[console.log](console.log) 第 131、197 行记录了先后发生的错误。

```text
[    2.408864] Initramfs unpacking failed: no cpio magic
[    3.941406] Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)
```

由于设置了 `panic=-1` 和 `-no-reboot`，虚拟机退出。宿主 QEMU 进程的返回码为 0，串口记录表明来宾启动失败。该试验只检验原文件能否直接作为所选内核的 initramfs。

4. 第二次使用 [control_init.c](control_init.c) 构造最小 CPIO，加载配套的 virtio_mmio 和 virtio_blk 模块，将原文件以 `format=raw,readonly=on` 接入。测试程序成功成为 PID 1，读取到 `/sys/block/vda/ro=1`，设备前 16 字节与样本一致。`/proc/partitions` 只列出 `vda`，未列出子分区。最后输出 `reboot: Power down`。这是分区识别对照，未运行任何固件程序。[control-build.log](control-build.log) 的 ELF 头属于这个测试程序。

## 服务与接口

没有获得固件进程、监听套接字、网络接口或 HTTP 响应。指定的 `GET /` 只进入了命令行参数。无可用转发端口，因此未执行 curl，也没有在其他虚拟机或宿主机上采集替代的 netstat 数据。未生成虚假的 `probes.txt` 或 `netstat.txt`。无法据此判断设备实际提供哪些服务。

## 复现与清理

在客户端执行以下命令可复现本次诊断，会覆盖同名运行日志。脚本校验本样本的 SHA-256，依赖同目录的 [check_compression.py](check_compression.py)、[control_init.c](control_init.c) 和 [sample.sha256](sample.sha256)，如已有 `_work` 则停止。脚本成功退出代表重现了记录的现象。

```sh
ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-27/out/commands.sh'
```

[commands.sh](commands.sh) 汇总实际命令、退出码记录和校验。工作文件清理范围只限本任务的 `_work/`。使用 `pgrep -a qemu-system` 确认进程，前后快照 [qemu.before.txt](qemu.before.txt) 与 [qemu.after.txt](qemu.after.txt) 仅保留 PID 和程序名。共享服务器上另有其他任务，未做干预。[qemu.own.after.txt](qemu.own.after.txt) 只记录同时匹配本任务 VM 名和 pidfile 路径的残留进程，空文件表示无匹配。

继续启动需要与这个版本对应的原厂解包工具及格式说明，或已解包的根文件系统。取得主程序 ELF 后才能按真实架构选择内核，恢复固件启动流程并测试 Web 服务。
