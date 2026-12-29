# B05-10 固件启动记录

在 Tsinghua 的 `~/lab_runs/B05-10/` 运行。主流程时间戳为 UTC+08:00，unblob 内部日志使用 UTC。样本大小 1,033,594 字节，运行前后的 SHA-256 相同，见 `sample.sha256` 和 `cleanup.log`。

**未进入固件用户态。** 首个阻塞点是提取 rootfs。唯一启动的虚拟机运行服务器提供的 Linux 内核，未执行样本中的程序。不能据此判断设备架构、Web 功能或升级兼容性。

## 解包和架构识别

1. `layout.txt` 记录了样本和工具的校验值、解包清单、命令输出和退出码。`binwalk -e` 返回 0，但解包目录中有 0 个文件。2/4 字节交换扫描也没有有效命中。`file` 返回 `data`，`readelf -h` 在原件上报告 `Not an ELF file - it has the wrong magic bytes at the start`。没有主程序可供单独检查。
2. `7z` 报告 `Can not open the file as archive`，`unsquashfs` 报告 `Can't find a valid SQUASHFS superblock on sample.fw`。在原始字节中没有发现 ELF、uImage、FIT、SquashFS、ASCII CPIO、UBI 或常用 gzip/xz 等文件头。`check_streams.py` 对常见压缩参数做有限检查，没有找到能输出至少 4 KiB 的候选流。该检查不覆盖所有封装方式。
3. `disk-check.log` 记录只读磁盘检查。未找到 MBR 标志或 LBA 1 的 GPT 头。由 `check_disk.py` 调用 libblkid 对每个剩余至少一扇区的 512 字节对齐偏移做探测，2,018 个起点均返回 1（未识别）。`qemu-img` 中的 `raw` 仅表示按原始字节处理。未发现可供挂载的分区，未在宿主机上挂载样本。UBI 和 UEFI 工具也未识别出有效卷。
4. 交叉检查使用 unblob 26.11.26 的识别模式。`unblob.log` 记录若干二进制 CPIO 和 compress 候选均未通过格式校验，最终 `all_chunks=[]`。`unblob-check.log` 是进程输出，`unblob.json` 是工具报告。块 Shannon 熵均值约 99.85%，仅凭此项无法推断具体封装。`arch-check.log` 保留了 binwalk -Y 的输出，退出码为 0，未识别出指令集。

## 两阶段启动

- **指定工具**。先在 `~/IotAgentQemu` 运行 `emu_boot_probe.py`，参数见 `commands.sh` 和 `probe-help.txt`。传入了实际为空的 binwalk 输出目录，仅验证工具在此次提取结果上的行为。返回码 1，`arch=unknown`、`web_daemon=""`、`outcome=UnsupportedArch`。此处是工具的前置检查，尚未启动 VM。`boot.log` 为标准输出和错误流。由于工具在写入 `--json` 之前提前返回，已将其打印的原始 JSON 逐字复制为 `boot.json`。
- **手动 QEMU**。使用 `qemu-system-arm` 10.2.1、virt、Cortex-A15、512 MiB、TCG 和服务器现有的 `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`，把原封不动的 `sample.fw` 传给 `-initrd`，检查它能否直接用作 Linux 初始根文件系统。选择 ARM 是因为该外部内核支持多种 initramfs 压缩格式，不能当作固件架构证据。未接入磁盘或网卡。完整启动命令见 `qemu-command.txt`，原始串口见 `console.log`。

内核在尝试运行 `/init` 之前失败。串口关键原文如下。

```text
Initramfs unpacking failed: invalid magic at start of compressed archive
Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)
```

`panic=-1` 触发立即重启，`-no-reboot` 使 QEMU 随即退出。`status.txt` 中外层命令退出码 0 不能用作固件启动成功的判据。

## 网络和兼容性

工具未分配 `host_port`，`GET /` 未发出。手动引导在用户态之前停止，未获得任何固件服务、监听端口、网卡状态或 HTTP 响应。没有可供 `curl` 连接的本机转发端口，也没有可执行 `ss` 或 `netstat` 的固件环境，因此未生成相应原始输出。Web 界面及升级流程均未验证。

## 复现与清理

在本地终端执行下列命令。脚本只针对当前哈希，重跑会刷新同名日志。若已有 `_work/` 则停止，以免删除他人的内容。

```sh
ssh -o BatchMode=yes Tsinghua 'cd ~/lab_runs/B05-10 && bash out/commands.sh'
```

补充检查由 `commands.sh` 调用 `disk-check.sh`、`arch-check.sh` 和 `unblob-check.sh`。最后一项通过 pip 下载 wheel 到 `_work/` 下的临时目录，仅扫描服务器本地文件。首次安装时 pip 提示临时 arpy 与现有 cle 的依赖要求不同，见 `unblob-install.txt`。临时依赖仅为 unblob 设置，未改动现有 Conda 环境。离线复现主要流程可设 `RUN_UNBLOB=0`。

脚本只清理本次工作目录和进程。用 `pgrep -a qemu-system` 按本任务的名称和路径筛选，`qemu-before.txt`、`qemu-after.txt` 为空表示未匹配。其他任务的 VM 不在本次范围内。

后续最有用的材料是对应型号和版本的厂商包格式说明、官方解包工具或同版本的已展开 rootfs。现有结果不足以断言样本损坏、采用特定封装或不含 Web 服务。
