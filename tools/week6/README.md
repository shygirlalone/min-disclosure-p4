# Week6 对比方案复现与性能测量

## 方案 3 · Mazu

实验版已具备 Tofino P4 数据面和 Python 检测流程。P4 按流采集包数、字节数、包长和入口时间戳。Python 从交换机快照提取特征，执行二维 FFT、单类检测和两轮模型更新验证。已有 33 轮真机采集，5320 帧全部经 Q0 返回。[实现与复现步骤](../week5/mazu/README.md) · [真机记录](../week5/mazu/HARDWARE.md)

复现使用固定 IPv4/UDP 流和合成样本，反馈及更新通过快照回放验证。真实加密流量验证和连续在线更新仍未覆盖。

## 单包时延与硬件资源

Tofino-1，BF-SDE 9.10.0，R4 与交换机 5/0 单口回环。时延来自 Case 2 共用 P4 的真机记录，每种方案取 40 轮各自的第一个数据包，全部在 Q0，记录的入队深度均为 0。硬件资源来自三套独立 P4 原型的编译报告。

| 方案 | Case 2 样本 | 最大 (ns) | 最小 (ns) | 平均 (ns) | 中位 (ns) | 独立原型 Stage | SRAM | VLIW | Gateway | Hashbit | ALU（Meter + Stats） | TCAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PLUS | 40 | 572 | 502 | 538.625 | 540 | 5 | 17 | 6 | 11 | 75 | 6（4 + 2） | 2 |
| Sidekick | 40 | 570 | 501 | 538.975 | 543 | 2 | 14 | 5 | 12 | 62 | 5（4 + 1） | 0 |
| Mazu | 40 | 571 | 502 | 537.850 | 539.5 | 4 | 14 | 7 | 6 | 101 | 5（4 + 1） | 0 |

时延逐包按 `（出口时间戳 − 入口时间戳）mod 2³²` 计算，反映数据包在共用流水线上的驻留时间，包含芯片内转发路径。取各轮序号 0 的数据包，处于竞争流量和反馈动作之前。测量范围止于交换机，Sidekick 的端点解码与重传和 Mazu 的主机特征计算与分类均在测量边界之外。[Case 2 真机记录](../week5/case2/HARDWARE.md) · [原始数据](../week5/case2_results/hardware.gz)

Stage 为 MAU 报告中有资源分配的物理 stage 编号数，PLUS 为 0–4，Sidekick 为 0–1，Mazu 为 0–3。其余列取各 stage 的分配总和。SRAM 和 TCAM 为 MAU 块数，VLIW 为指令槽数，Hashbit 为哈希输出位数，ALU 合计报告的 Meter ALU 和 Stats ALU。资源包括回环及观测逻辑。[PLUS 报告](../week5/plus_results/mau.resources.log) · [Sidekick 报告](../week5/sidekick_results/mau.resources.log) · [Mazu 报告](../week5/mazu_results/mau.resources.log)

**独立原型同条件真机测时待完成。** 在独占测试窗口分别加载 PLUS、Sidekick、Mazu，统一帧长、发包速率与测量边界，记录有效样本数以及最大、最小、平均和中位时延。上表的 Case 2 时延保留为共用流水线参考。

在仓库根目录运行以下命令复算当前表格。

```bash
python tools/week6/baseline_comparison.py
```
