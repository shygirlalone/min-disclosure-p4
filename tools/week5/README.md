# Week5 · 加密传输最小披露

三套对比原型及第一组双 CM Sketch 实验均已在 Tofino-1、BF-SDE 9.10.0 上运行。每个目录的 README 说明实验适配和复现条件。代码仅适用于独占回环测试床。

| 方案 | 复现范围 | 真机验收 | SRAM / TCAM / Map RAM |
|---|---|---|---|
| [PLUS](plus/README.md) | PyPLUSPacket、CAT、PSN/PSE、自定义优先级 PCF | 1002 帧，q0 和 q3 命中 | 17 / 2 / 12 |
| [Sidekick](sidekick/README.md) | 作者 quACK Rust 核心，阈值 2，查询式反馈和补发 | 6559 帧，反馈收到至补发提交 P50 26.765 μs | 14 / 0 / 10 |
| [Mazu](mazu/README.md) | 双平面、2D DFT、独立单类分类器和两轮反馈更新 | 5320 帧，单流特征生成加分类 P50 178.072 μs | 14 / 0 / 10 |

资源取自各自编译器报告，包含验证逻辑。三种时延的测量边界不同，不宜直接比较。Sidekick 未集成完整 QUIC，Mazu 使用合成样本，不能据此推断生产检测精度。

## Case 1 · 双 CM Sketch 实测

[实验设计与复核说明](cms/README.md) · [交互报告，下载后浏览器打开](cms_results/report.html) · [全部分类指标](cms_results/summary.csv) · [高估明细](cms_results/errors.csv) · [逐流计数](cms_results/flows.csv)

每种策略每个场景有 256 个配对哈希种子，每个种子 10 条流、200 个数据包。每次从两张 3×32 表中选择一张，取三个桶的最小计数增量。以下为高估次数，每格分母 2560，零低估。

| 策略 | 均匀稳定 | 均匀突发 | 偏斜稳定 | 偏斜突发 |
|---|---:|---:|---:|---:|
| min_disc 动作标签，冲突优化 4/6 | 0 | 0 | 0 | 0 |
| PLUS PCF，同一分组 | 0 | 0 | 0 | 0 |
| Sidekick 适配，默认流哈希 | 10 | 10 | 10 | 10 |
| Mazu 适配，历史异常分数排序 | 8 | 8 | 4 | 5 |
| 固定流号 4/6 对照 | 6 | 6 | 6 | 6 |

正式测量共 5120 轮，51200 次逐流估计，1024000 个计数数据包，加预观察和控制帧共 1259520 帧。排除了之前的 6170 帧预检。原始硬件回包桶值与每批 BFRT 快照交叉核对。

本次观察到的精度差异来自分流策略。PLUS 使用同一映射时也没有高估，不能宣称动作标签本身提高精度。固定 4/6 仍会产生冲突。偏斜场景前两条流分别占 50%、30%，按 15% 阈值识别重流时所有方法的 ACC、Precision、Recall、F1 均为 100%。均匀场景每流占 10%，没有真实正例，Recall 和 F1 不适用。

在本目录运行 Python 3.8+ 和 NumPy。第一条命令会从四批压缩记录重算 CSV，第二条重新生成离线交互报告。

```bash
python -B cms/analyze.py cms_results
python -B cms/report.py
python -B sidekick/verify.py
python -B mazu/verify.py
```

## Case 2 · 目标流拥塞缓解实测

[代码及复算说明](case2/README.md) · [真机报告](case2/HARDWARE.md) · [实测汇总](case2_results/hardware_summary.csv) · [逐轮数据](case2_results/hardware_trials.csv) · [原始记录](case2_results/hardware.gz)

4 种场景 × 5 种处理方式 × 10 个配对种子，共 200 轮、80,000 个正式数据包。包含 min_disc、PLUS、Sidekick、Mazu 和 FIFO。使用共用 P4 流水线及实验适配策略。sim_ 开头的文件仅供离线仿真对照。

## 等动作对比与完整观测版优化实验 · 2026-12-20

[三组结果](equal_v1_compiled/RESULTS.md) · [16 个编译目标](equal_v1_compiled/targets.txt) · [P4 源码](equal_v1_compiled/p4/) · [运行编号与指标](equal_v1_compiled/audit.csv) · [复核说明](equal_v1_compiled/README.md)

Tofino-1，SDE 9.10.0。双 CM Sketch、优先级调度各含四种实现和一个公共基线，另有六个 min_disc 观测版对照。这里记录独立编译的硬件资源和 MAU 处理周期，未加载或打流。任务版、完整观测版和 Week6 的后续工作应分开解读。
