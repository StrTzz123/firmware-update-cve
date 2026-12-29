# B10-09 仿真证据复核（报告 Agent，2026-12-29 UTC）

本目录是报告撰写 Agent 对 Codex 仿真记录（上一级目录，2026-12-28）的复核与补充运行，全部为服务器上的真实输出。

## 做了什么

| 步骤 | 命令 / 脚本 | 原始记录 |
| --- | --- | --- |
| 独立解包（标准库 + 7z） | `poc/unpack.py` | `davtool_info.txt` 首部（布局）；解包偏移与 Codex 的 `rebuild.log` 逐项一致 |
| 元数据解码 / 篡改演示 | `poc/davtool.py info` / `tamper` | `davtool_info.txt`、`davtool_tamper.txt` |
| 全系统 QEMU（整机 1 次，最终运行） | `poc/emu/run_vm.py _work ~/datasets/kernels/arm_virt _work/emu 1` | `run.json`（完整 QEMU 命令、PID、耗时）、`console.log`（串口原始字节）、`console_clean.log`（去 ANSI/CR）、`qemu.log` |
| Level-2 qemu-user | `qemu-arm -L $W/rootfs1 $W/rootfs1/bin/ded …` | `qemu_user_ded.log` |
| 内核字符串 | `strings -a -t x <kernel Image #1>` | `kernel_strings.txt` |

说明：

- 最终一次全系统运行时间为 `run.json` 中的 `utc`（2026-12-29T03:15:22Z），耗时 26.1 s，`snapshot` 与 `commands_done` 均为
  true；QEMU 由脚本按 PID 终止。此前同一脚本还跑过 3 次（调整串口标记/命令长度），观察到的厂商行为完全相同，日志未保留。
- 收尾时从空的 `_work/` 用 `bash poc/reproduce.sh` 把 README 中的全部命令完整重跑了一遍（2026-12-29T03:22:53Z–03:23:26Z）：
  解包、`info`、`tamper` 输出与上面两份 txt 一致，`run_vm.py` 退出码 0（`run_reproduce_sh.json`，28.2 s），
  串口记录 `console_clean_reproduce_sh.log` 与 `console_clean.log` 只有内核时间戳、PID 和日期不同。
- 与 Codex 记录的差异：本目录的运行没有配置网卡，只使用串口控制台；观察脚本在快照后额外向厂商 `inittab` 拉起的
  控制台 shell 键入了几条只读命令（`id`、`awk`、`ls`、`/bin/ded -d …`）。厂商 init、inittab、rcS 脚本与二进制均未修改。
- 厂商内核在 QEMU 上没有串口输出（Codex 的 `native*/`、`zimage*/`），Debian 内核没有 CramFS 与 Hi3521A 设备，因此
  `mount -t cramfs` 报 `No such device`，`/bin/ded` 报 `Open hikded fail. errno[2]`（设备节点 `/dev/hikded` 不存在）。
  应用层（Web 升级入口）在仿真中没有启动，伪造包被设备接受/刷写这一步**未做动态验证**。
- `console_clean.log` 第 266–268 行的顺序（`=== LAB_SNAPSHOT_END ===` 之后才出现 `+ /home/start.sh` / `not found`）来自后台
  `sh -x` 进程与观察脚本输出的交错，不是两次执行。
