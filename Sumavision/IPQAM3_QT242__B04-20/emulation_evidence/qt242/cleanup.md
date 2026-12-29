## 结束核验

本次 15 轮 QEMU 的起止时间无重叠，所有退出码均为 0。已按记录的 PID 和实验路径过滤 `pgrep -a qemu-system`，本实验匹配数为 0，现场其他两个 QEMU 未动。最后两轮的回环转发端口均已关闭，整个 `~/lab_runs/B04-20/_work/` 已删除。见 `pgrep.after.txt`、`runs.tsv`、`checks.txt` 和 `inputs.after.sha256`。原样本与探针脚本的 SHA-256 和开始记录一致。主要产物的校验值在 `evidence.sha256`，从实验根目录执行 `sha256sum -c out/evidence.sha256` 即可核对。
