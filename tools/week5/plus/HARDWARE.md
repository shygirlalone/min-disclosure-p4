# PLUS 真机验收记录

R4 enp101s0f1 ↔ Tofino-1 5/0，dev 164，10G，无 FEC。编译器 9.10.0，Run ID 11f647c60ab14bce，源文件 SHA-256 为 b0bb61c11e5c5dda6b3eaac06d41ba5fc5271acf95deed04f48b911ad420bf70。

原长度组合条件超出 Tofino 网关 PHV 输入限制。改用 lengths 范围匹配表并初始化解析器元数据。编译结果 0 错误、3 警告，含两处解析器循环展开及一处 ingress deparser 临时字段可能未初始化。正常测试帧逐字节返回一致，未穷举畸形输入。

| 运行记录 | 起始 PSN | 帧数 | q0 前后 | q3 前后 | 主机回环 p50 / p95 (μs) |
|---|---:|---:|---|---|---|
| run_1_-1 | 1 | 2 | 0 → 2 | 0 → 0 | 预检 |
| run_101_-1 | 101 | 500 | 2 → 502 | 0 → 0 | 14.619 / 16.261 |
| run_601_3 | 601 | 500 | 502 → 502 | 0 → 500 | 14.668 / 16.308 |

复现时在 R4 的程序目录使用 sudo python3 -B plus.py --iface enp101s0f1 --count 250 --start 101。第二轮改为 --start 601 并增加 --priority 3。每帧 128 字节，不含 FCS。每轮 10 个 CAT 各增加 50 帧，最后一对 PSN/PSE 全部匹配。p95 采用最近秩。主机时间包括内核、网卡和链路，不能当作芯片时延。实测仅涉及单口串行回环，未测试拥塞、吞吐和其余队列。

编译报告 metrics.json 的 MAU 分配为 SRAM 17、TCAM 2、Map RAM 12、逻辑表 13。延迟模型为 ingress 102 cycles、egress 168 cycles。以上含观测计数及转发开销，未扣空白程序基线。plus_results 内的 jsonl 为主机逐帧记录，同名 json 为 BFRT 前后快照，空队列省略。
