# Week5 对比方案单包时延与硬件资源

Tofino-1，BF-SDE 9.10.0，R4 与交换机 5/0 单口回环。时延来自 Case 2 共用 P4 的真机记录，每种方案取 40 轮各自的第一个数据包，全部在 Q0，记录的入队深度均为 0。硬件资源来自三套独立 P4 原型的编译报告。

| 方案 | Case 2 样本 | 最大 (ns) | 最小 (ns) | 平均 (ns) | 中位 (ns) | 独立原型 Stage | SRAM | VLIW | Gateway | Hashbit | ALU（Meter + Stats） | TCAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PLUS | 40 | 572 | 502 | 538.625 | 540 | 5 | 17 | 6 | 11 | 75 | 6（4 + 2） | 2 |
| Sidekick | 40 | 570 | 501 | 538.975 | 543 | 2 | 14 | 5 | 12 | 62 | 5（4 + 1） | 0 |
| Mazu | 40 | 571 | 502 | 537.850 | 539.5 | 4 | 14 | 7 | 6 | 101 | 5（4 + 1） | 0 |

时延逐包按 `（出口时间戳 − 入口时间戳）mod 2³²` 计算，反映数据包在共用流水线上的驻留时间，包含芯片内转发路径。取各轮序号 0 的数据包，处于竞争流量和反馈动作之前。三套独立原型的同条件单包时延待测。此处的时延也不含 Sidekick 的端点解码与重传，以及 Mazu 在主机上的特征计算与分类。[Case 2 真机记录](case2/HARDWARE.md) · [原始数据](case2_results/hardware.gz)

Stage 为 MAU 报告中有资源分配的物理 stage 编号数，PLUS 为 0–4，Sidekick 为 0–1，Mazu 为 0–3。其余列取各 stage 的分配总和。SRAM 和 TCAM 为 MAU 块数，VLIW 为指令槽数，Hashbit 为哈希输出位数，ALU 合计报告的 Meter ALU 和 Stats ALU。资源包括回环及观测逻辑。[PLUS 报告](plus_results/mau.resources.log) · [Sidekick 报告](sidekick_results/mau.resources.log) · [Mazu 报告](mazu_results/mau.resources.log)

```bash
python tools/week5/baseline_comparison.py
```
