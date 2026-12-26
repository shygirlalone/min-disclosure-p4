# Q3 优先级调度手动复测 · 2026-12-26

[资源占用率版](Q3_resource_percent.xlsx) · [资源数量版](Q3_retest.xlsx) · [汇总 CSV](summary.csv) · [逐包数据](raw/)

| 方案 | 最大 ns | 最小 ns | 平均 ns | 中位 ns | Stage | SRAM | VLIW | Gateway | Hash Bit | ALU | TCAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| min_disc |416|403|409.338|408|4|13|7|8|141|2|0|
| PLUS |448|438|440.911|440|4|20|6|15|77|6|0|
| Sidekick |431|419|424.900|424|4|20|9|11|223|5|0|
| Mazu |451|439|444.637|443|4|21|7|12|189|6|0|

四套 eq_queue 程序独立运行。Tofino-1、BF-SDE 9.10.0、10 Gbps 单口回环、256 字节帧、目标 500 pps。每组 1,100 条记录，剔除前 100 条预热，正式样本均请求并实际使用 Q3。芯片驻留时间按 (egress − ingress) mod 2³² 计算，包含排队。网卡回环时间按 rx_ns − tx_ns 计算，单列在 Excel 和 CSV 中。比较范围只含给定调度动作的数据平面执行，不含主机决策与模型推理。

资源来自本轮手工编译的 mau.resources.log 和 table_summary.log 终端记录。Stage 统计有资源占用的阶段，ALU 合计 Meter ALU 和 Stats ALU。复测目录不含完整编译日志。运行 python -B verify.py 可离线校验文件并复算时延。与 12 月 21 日的 equal_results 分开保存。

百分比版按 4 个已用阶段的合计容量计算，与同名归档编译报告的 Average 口径一致。综合 ALU 占用率以 Meter ALU 和 Stats ALU 合计用量除以 32，另列两类独立占用率。
