# Case2 目标流拥塞缓解真机记录

2026-12-19，R4 enp101s0f1 与 Tofino-1 5/0 dev164 单口回环，BF-SDE 9.10.0。Case2 共用一套 P4 流水线。真机结果以本文和 hardware 开头的文件为准。

10 条流，4 种形态 × 5 种处理方式 × 10 个配对种子。每轮先发 200 个预热包，然后发 200 个竞争包。均匀时每流 20 包，偏斜时目标 100 包、次大流 60 包、其余各 5 包。稳定间隔计划 170 μs，突发每 3.4 ms 发一组 20 包，组内计划间隔 2 μs。R4 Python 用户态发送和闭环反馈存在抖动，实际到达时间见原始数据。10G 端口限速约 20 Mbps，硬件回读 20015 kbps，突发桶 1024 字节。Q3 最高优先级，Q0 最低。

用交换机全局时间戳低 32 位作模差，减去 30 包标定的空载驻留中位数 545 ns，负值截零，作为排队时间估计。未用短位宽 deq_timedelta 直接计算毫秒时延。竞争阶段首个等待至少 1 ms 的目标包出流水线时触发，50 ms 内连续 5 个新目标包等待不超过 0.4 ms 且此前目标包全部出流水线算恢复。失败轮的 recovery_ns 留空。target_ms 和 background_ms 为触发后新到包各轮 P95 的中位数，包含失败轮。completion_ms 从竞争首包入交换机至目标流最后一包出交换机。

|场景|方案|恢复次数/10|目标 P95 ms|背景 P95 ms|目标完成 ms|
|---|---|---:|---:|---:|---:|
|uniform_stable|min_disc|5|0.59|6.904|33.806|
|uniform_stable|PLUS|7|0.643|6.841|33.74|
|uniform_stable|Sidekick|9|4.996|5.153|57.197|
|uniform_stable|Mazu|0|7.338|7.211|40.515|
|uniform_stable|FIFO|0|6.659|6.53|40.018|
|uniform_burst|min_disc|7|0.971|9.176|30.893|
|uniform_burst|PLUS|8|0.91|9.147|30.885|
|uniform_burst|Sidekick|4|7.084|7.255|58.492|
|uniform_burst|Mazu|1|9.98|9.721|40.459|
|uniform_burst|FIFO|0|9.478|8.682|40.13|
|skew_stable|min_disc|10|0.653|11.25|34.127|
|skew_stable|PLUS|10|0.634|11.112|34.101|
|skew_stable|Sidekick|10|0.98|1.016|60.47|
|skew_stable|Mazu|2|8.875|9.136|41.435|
|skew_stable|FIFO|0|6.581|6.479|40.528|
|skew_burst|min_disc|1|2.257|13.548|32.79|
|skew_burst|PLUS|0|2.223|13.528|33.021|
|skew_burst|Sidekick|10|1.981|2.512|61.137|
|skew_burst|Mazu|2|6.237|12.506|36.857|
|skew_burst|FIFO|0|8.728|8.679|40.5|

min_disc 采用优先级标签，PLUS 逐包请求同级优先级。Sidekick 采用交换机累计反馈差分和实验性目标流减速一半，Mazu 用已有模型选异常流提升优先级。FIFO 为无干预对照。Sidekick 在偏斜突发中恢复 10 次，但目标完成中位数 61.137 ms，min_disc 为 32.790 ms。min_disc 与 PLUS 都会增加背景流排队。上述比较仅适用于本测试配置，无法代表完整协议排名。

正式 80000 包全部收到，Q0 74389，Q3 5611。加上预试 8000 包和两组标定 60 包，硬件计数 Q0 81879、Q3 6181 与返回数据完全一致。控制帧未计入。用 Python 3.8+ 和 NumPy 在 case2 下运行 python analyze_hw.py 可从 ../case2_results/hardware.gz 复算 CSV。live.py 是有实际发包行为的 R4 入口，仅限已部署并独占的测试床。包内不含登录助手。
