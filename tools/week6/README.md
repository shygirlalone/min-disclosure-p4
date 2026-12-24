# Week6 对比方案复现与性能测量

[下载单包时延与硬件资源对比表（Excel）](Tofino_comparison.xlsx) · 双 CMS 与优先级调度，每组 1,000 个正式样本。两页分别列出芯片驻留时间与资源、网卡回环时间与编译编号。

## 方案 3 · Mazu

实验版已具备 Tofino P4 数据面和 Python 检测流程。P4 按流采集包数、字节数、包长和入口时间戳。Python 从交换机快照提取特征，执行二维 FFT、单类检测和两轮模型更新验证。已有 33 轮真机采集，5320 帧全部经 Q0 返回。[实现与复现步骤](../week5/mazu/README.md) · [真机记录](../week5/mazu/HARDWARE.md)

复现使用固定 IPv4/UDP 流和合成样本，反馈及更新通过快照回放验证。真实加密流量验证和连续在线更新仍未覆盖。

## 同一任务下的独立构建对比

2026-12-21，逐一核对并加载 [Week5 编译归档](../week5/equal_v1_compiled/RESULTS.md) 中的十个二进制文件。Tofino-1 dev164 单口回环，10 Gb/s、无 FEC。每组固定流 1、种子 0、256 字节以太帧（不含 FCS），目标速率 500 包/秒。前 100 包按 20、60、20 包依次测试默认动作、启用和回退。后 1000 包固定请求 CMS 银行 1 或优先队列 Q3。控制帧和预热包单独处理，正式样本共 10000 个。

### 双 CM Sketch

|方案|芯片最大 ns|最小 ns|平均 ns|中位 ns|网卡回环中位 ns|SRAM|TCAM|
|---|---:|---:|---:|---:|---:|---:|---:|
|公共执行基线|438|425|431.387|430|1344|17|0|
|min_disc|458|446|451.751|451|1357|23|0|
|PLUS|504|495|497.071|496|1408|31|0|
|Sidekick|497|484|490.432|489|1408|30|0|
|Mazu|520|507|513.455|512|1421|31|0|

### 优先级调度

|方案|芯片最大 ns|最小 ns|平均 ns|中位 ns|网卡回环中位 ns|SRAM|TCAM|
|---|---:|---:|---:|---:|---:|---:|---:|
|公共执行基线|396|383|389.671|388|1293|6|0|
|min_disc|416|403|409.168|408|1318|13|0|
|PLUS|449|439|441.600|441|1344|20|0|
|Sidekick|432|420|425.744|424|1331|20|0|
|Mazu|451|439|444.407|443|1344|21|0|

芯片驻留时间按出口、入口全局时间戳低 32 位做模差。网卡回环按同一块网卡的硬件 RX 减 TX 计算。两组均逐帧检查返回的动作和实际队列。CMS 额外核对三个桶的写入前值，Sidekick 核对摘要前值。调度组五个程序的正式样本均走 Q3。公共执行基线直接回放动作。min_disc 任务版只含本任务所需的标签、缓存和执行路径。比较限于给定动作下的单流执行成本，未包含完整合同、上报、主机决策或拥塞恢复。

在仓库根目录运行 `python -B tools/week6/equal_summary.py`，可从[十组原始样本](equal_results/)复算两种时延的四项统计量。独占测试床上每次冷启动一套匹配的构建，启用 5/0 和 R4 硬件收发时间戳，在 R4 执行 `sudo python3 -B tools/week6/equal_latency.py cms min_disc`。任务可选 `cms`、`queue`，方案可选 `common`、`min_disc`、`plus`、`sidekick`、`mazu`。脚本依赖 Week5 编码器、参考模型、vendor 和 source 目录。

## 独立原型单包时延与硬件资源

2026-12-19，在 Tofino-1（BF-SDE 9.10.0）上依次加载三套独立 P4 原型。R4 的 `enp101s0f1` 与交换机 5/0（dev 164）以 10 Gb/s、无 FEC 单口回环。每套使用 256 字节 Ethernet 帧（不含 FCS），按 2 ms 间隔发包，目标速率 500 包/秒。每套前 100 帧预热，后 1,000 帧全部纳入统计。

逐包时延为同一块网卡的硬件 RX 时间戳减硬件 TX 时间戳。该口径包含网卡、往返链路和交换机转发，时间戳由网卡产生。Python 负责定速发包、匹配原样返回的帧并统计样本。该数据可比较相同测试链路下三套独立原型的实际转发时延。芯片内部流水线驻留时间另见下方 Case 2 参考。

| 方案 | 样本 | 实测发包速率（包/秒） | 最大 (ns) | 最小 (ns) | 平均 (ns) | 中位 (ns) | Stage | SRAM | VLIW | Gateway | Hashbit | ALU（Meter + Stats） | TCAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PLUS | 1000 | 500.012 | 2112 | 1267 | 1328.088 | 1305 | 5 | 17 | 6 | 11 | 75 | 6（4 + 2） | 2 |
| Sidekick | 1000 | 500.017 | 1868 | 1254 | 1314.582 | 1292 | 2 | 14 | 5 | 12 | 62 | 5（4 + 1） | 0 |
| Mazu | 1000 | 499.987 | 2048 | 1267 | 1325.830 | 1306 | 4 | 14 | 7 | 6 | 101 | 5（4 + 1） | 0 |
| min_disc 原版 | 1000 | 500.018 | 4813 | 1420 | 1478.522 | 1459 | 12 | 73 | 37 | 50 | 662 | 15（15 + 0） | 12 |
| min_disc 合并寄存器 | 1000 | 500.007 | 2189 | 1446 | 1504.006 | 1485 | 12 | 71 | 37 | 47 | 606 | 14（14 + 0） | 11 |
| min_disc 精简判决与槽位映射 | 1000 | 500.018 | 2330 | 1459 | 1509.645 | 1497 | 12 | 63 | 32 | 47 | 606 | 14（14 + 0） | 9 |
| min_disc 缩短动作与上报路径 | 1000 | 500.001 | 1958 | 1408 | 1451.072 | 1446 | 11 | 63 | 28 | 43 | 622 | 14（14 + 0） | 10 |
| min_disc 有效期优化 | 1000 | 500.019 | 1561 | 1408 | 1442.729 | 1446 | 11 | 61 | 28 | 47 | 622 | 14（14 + 0） | 6 |

前五行使用 12 月 19 日的实测记录。五个 min_disc 版本使用已登记的 IPv4/TCP 流和空动作缓存，三个对比原型使用各自的 IPv4/UDP 路径。单独精简判决表的中间构建只有编译报告。

2026-12-21，将协作者的 md_bits 有效期判断移植到缩短路径版。入口和出口用最高位及特殊值判断有效期合法性，按最高置位划分 15 个互斥前缀，精确覆盖相对差值 1–32767。默认版预测周期仍为 194 + 267，TCAM 减少 4 块、SRAM 减少 2 块、Gateway 增加 4 个。单轮中位数持平。[样本](latency_results/min_disc_bits.csv) · [资源](latency_results/min_disc_bits_mau.txt)

观测版每轮 100 帧，依次实测 Q0、Q3、Q1、Q0、Q0，撤销后两侧标签清零。第 1 和第 401 帧收到 context 1 和 2，路径等级分别为 0 和 15。追加下发 4096 tick 的 Q3 标签，紧接着下发非法有效期 32768 的 Q1 标签。等待 10 ms 后以约 1 ms 间隔发送 100 帧，再等 300 ms 后发送 100 帧。两批合计 Q3 +100、Q0 +100、Q1 +0，动作字仍为 768。过期后停止执行，显式撤销时才清空缓存。[验收快照](latency_results/min_disc_bits_actions.json)

缩短路径版在入口匹配后直接写队列或端口，出口直接比较上报版本。相对上一版，默认构建 Stage 从 12 降到 11，中位时延减少 51 ns，平均减少 58.573 ns。Hashbit 增加 16，TCAM 增加 1 块。表中采用此前默认构建的回环测量和编译报告。[时延样本](latency_results/min_disc_short.csv) · [默认版 MAU 资源](latency_results/min_disc_short_mau.txt)

精简判决与槽位映射版将三项差值的高四位用于三态匹配，并直接使用已授权的流号 1–15 作为标签槽位。与合并寄存器版相比，SRAM 减少 8 块，VLIW 减少 5，TCAM 减少 2 块，Hash Dist Unit 从 9 增至 15。单轮中位时延增加 12 ns，平均增加 5.639 ns。正式测量时流 1 包序号从 0 增至 1100。[时延样本](latency_results/min_disc_slots.csv) · [默认版 MAU 资源](latency_results/min_disc_slots_mau.txt)

三套原型分别发送并收到 1,100 帧，Q0 的硬件出队计数均从 0 增至 1,100，Q1–Q7 均为 0。PLUS 测 CAT 1 基本头路径，Sidekick 测流 1 的标识累加路径，Mazu 测流 1 的包长及入口时间记录路径。实测发包速率按正式样本的首尾硬件 TX 时间差计算。[PLUS 样本](latency_results/plus.csv) · [Sidekick 样本](latency_results/sidekick.csv) · [Mazu 样本](latency_results/mazu.csv)

Stage 为 MAU 报告中有资源分配的物理 stage 编号数，PLUS 为 0–4，Sidekick 为 0–1，Mazu 为 0–3。其余列取各 stage 的分配总和。SRAM 和 TCAM 为 MAU 块数，VLIW 为指令槽数，Hashbit 为哈希输出位数，ALU 合计报告的 Meter ALU 和 Stats ALU。资源包括回环及观测逻辑。[PLUS 报告](../week5/plus_results/mau.resources.log) · [Sidekick 报告](../week5/sidekick_results/mau.resources.log) · [Mazu 报告](../week5/mazu_results/mau.resources.log)

精简判决与槽位映射版单独开启 `MD_WEEK4_QUEUE_OBSERVE` 验收。流 1 下发优先级 3、更新为 1、撤销后三轮各 100 帧，硬件实际出队依次为 Q3、Q1、Q0。动作字依次为 768、256、0，撤销后入口和出口标签缓存同时清零。[槽位映射版验收快照](latency_results/min_disc_slots_actions.json)

## 缩短路径版真机验收

2026-12-21，在同源 P4 上开启 `MD_WEEK4_QUEUE_OBSERVE`，按 flow 1 的硬件 `egress_qid` 统计每轮出队增量。R4 逐帧核对回包和上报头，500 帧全部收到。队列和负载阈值均为 16，路径阈值为 1。测试脚本直接下发合同允许的动作，控制面在撤销后将路径等级从 0 调到 15，单独验证状态变化上报。

| 测试阶段 | 实际出队增量 | 入口动作字 | R4 收到的状态上报 |
|---|---|---:|---|
| 初始路径等级 0 | Q0 +100 | 0 | 第 1 帧，context 1，路径 0 |
| 设置优先级 3 | Q3 +100 | 768 | 无 |
| 更新为优先级 1 | Q1 +100 | 256 | 无 |
| 撤销 | Q0 +100 | 0 | 无 |
| 路径等级改为 15 | Q0 +100 | 0 | 第 401 帧，context 2，路径 15 |

撤销后入口和出口标签缓存均为 0。两份报告的 flow_id 均为 1，队列和负载等级均为 0。稳定期间没有重复上报。[逐轮计数、缓存和原始报告头](latency_results/min_disc_short_actions.json)

## min_disc 动作寄存器合并前后

两套默认构建均在同一 Tofino-1、BF-SDE 9.10.0 和 5/0 回环链路上实测。使用已登记的 IPv4/TCP 流，流 ID 和槽位均为 1，缓存为空。每套发送 1,100 个 256 字节帧（不含 FCS），前 100 个预热，后 1,000 个统计。目标速率同为 500 包/秒，正式样本的实测速率分别为 500.018 和 500.007 包/秒。以 R4 网卡硬件 RX 减 TX 时间戳，交换机包序号为每次测量增加 1,100。

合并版用一个 32 位动作字保存原来两个寄存器中的 8 位优先级和 8 位目标端口。标签更新写入两个字段，撤销清零整个动作字。SRAM 减少 2 块，Gateway 减少 3 个，Hashbit 减少 56 位，ALU 和 TCAM 各减少 1，Stage 和 VLIW 数量相同。单轮测试的平均和中位时延分别增加 25.484 ns 和 26 ns，最大值降低 2624 ns。单轮最大值不足以判断尾时延改善。

动作验收使用同源的 `MD_WEEK4_QUEUE_OBSERVE` 构建。下发优先级 3、更新为 1、撤销后各发送 100 帧，实际出队增量依次是 Q3 +100、Q1 +100、Q0 +100。撤销后 ingress 动作字和两侧标签缓存均为 0。另下发重定向标签，读回目标端口 172、优先级 0，再撤销并读回清零。重定向试验验证了缓存写入与清除，未发数据包验证端口 172 的实际收包。[动作与出队快照](latency_results/min_disc_actions.json)

[原版时延样本](latency_results/min_disc_before.csv) · [合并版时延样本](latency_results/min_disc_after.csv) · [原版 MAU 资源](latency_results/min_disc_before_mau.txt) · [合并版 MAU 资源](latency_results/min_disc_after_mau.txt)

## Case 2 共用流水线参考

Tofino-1 单口回环真机记录。每种方案取 40 轮各自的第一个数据包，全部在 Q0，记录的入队深度均为 0。

| 方案 | 样本 | 最大 (ns) | 最小 (ns) | 平均 (ns) | 中位 (ns) |
|---|---:|---:|---:|---:|---:|
| PLUS | 40 | 572 | 502 | 538.625 | 540 |
| Sidekick | 40 | 570 | 501 | 538.975 | 543 |
| Mazu | 40 | 571 | 502 | 537.850 | 539.5 |

时延逐包按 `（出口时间戳 − 入口时间戳）mod 2³²` 计算，反映数据包在共用流水线上的驻留时间，包含芯片内转发路径。取各轮序号 0 的数据包，处于竞争流量和反馈动作之前。测量范围止于交换机，Sidekick 的端点解码与重传和 Mazu 的主机特征计算与分类均在测量边界之外。[Case 2 真机记录](../week5/case2/HARDWARE.md) · [原始数据](../week5/case2_results/hardware.gz)

## 复测与复算

在独占测试窗口分别加载三套原型并启用交换机 5/0 端口。R4 上先读取网卡原有的硬件时间戳设置，再启用硬件 TX 和全包硬件 RX 时间戳。对每套已加载的原型，在 R4 执行 `sudo python3 -B measure_latency.py <plus|sidekick|mazu> enp101s0f1`，保存标准输出的 CSV。测试结束后恢复网卡原设置。

测 min_disc 时，在交换机上从仓库根目录运行 `python3 -B -m tools.week6.min_disc_hw --setup` 注册测试 TCP 流和合同。在 R4 将测时脚本的原型参数改为 `min_disc`。动作验收加载合并后的观测构建并重新执行设置，在 R4 依次运行 `sudo python3 -B -m tools.week6.min_disc_actions enp101s0f1 <q3|q1|revoke> --count 100`，每轮之后在交换机运行 `python3 -B -m tools.week6.min_disc_hw` 读取快照。

在仓库根目录运行以下命令，依次复算完整对比表、三套对比原型、Case 2 和 min_disc 各版本。

```bash
python tools/week6/baseline_comparison.py --all
python tools/week6/baseline_comparison.py
python tools/week6/baseline_comparison.py --case2
python tools/week6/baseline_comparison.py --min-disc
```
