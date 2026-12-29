# B04-20 · QT242 固件 QEMU 启动记录

**VxWorks 和业务模块已启动，Web 服务有实测响应。** 这是有条件的冷启动。样本是子卡升级包，实验补了测试用主板启动配置、仿真 NOR 和部分外设。没有修改样本，也没有验证实际刷写、真实 FPGA 数据处理或和主板联机的效果。

在 `qt242/final/usart0.log` 中，VxWorks 5.5.1 先挂载 DosFs，读取 cardId 80 和测试配置，三次打印 `config fpga ok.`，随后输出 `load app ok` 和 `over load time 124051 loaded = 1`。124051 是来宾 tick 计数。moduleShow 下有 `appFile.out`，任务列表可见 `WebServer  websvxmain`、`tRtspdTask`、`tSnmpServe`、`tUpdata`、`tFtpdTask`、`tTelnetd` 与 `tPortmapd`。

## 接口和监听

| 观测位置 | 实测 |
|---|---|
| 来宾 eMac0 | 192.168.1.101/24，MAC 00:24:68:01:01:01，启动信息中的网关 192.168.1.1 |
| 来宾 lo0 | 127.0.0.1/8 |
| 来宾 TCP LISTEN | 21、23、80、111、554、1023、6069、6320 |
| 来宾 UDP 绑定 | 111、161、7531、20000、49156、53248 |
| 宿主机最后一轮 | 127.0.0.1:49965 → 192.168.1.101:80，由 QEMU user 网络转发，退出后不再保留 |

任务和端口与 FTP、Telnet、HTTP、RPC portmapper、RTSP、SNMP 相符。只对 HTTP 做应用层验证。其余端口未按端口号猜测用途，未向升级任务发送指令。
