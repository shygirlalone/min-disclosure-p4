# Mazu 双平面异常检测实验版

原论文 [Zhang 等，SIGCOMM 2025，Achieving High-Speed and Robust Encrypted Traffic Anomaly Detection with Programmable Switches](https://grace-liu.github.io/static/papers/25-SIGCOMM-mazu.pdf)。依据原文第 1–2 页实现 FTP、FVG、2D DFT、仅正常样本训练、告警及误报触发更新。三页论文没有给出足以还原生产模型的全部特征、决策函数和超参数。此目录是独立实现，下面标明本实验选择。

## 系统与输入

- Tofino-1 只解析 Ethernet、无选项未分片 IPv4、UDP。固定五元组为 192.0.2.1 到 192.0.2.2，源端口 40001..40010，目的端口 443。识别 10 个独立流，不解析载荷或接收标签。专用实验端口原样回环，其他流量丢弃。请勿用于生产链路或共享实验时段。
- 数据面每流 32 位包数和 IP 字节数，环形表按包计数低 4 位记录最近 16 个 IP 总长度和入口时间戳。时间戳取 global_tstamp[41:10]，每刻度 1024 ns。按同一 pipe 的相邻静止快照做 32 位差分。每窗口最多支持 100 万包，间隔不能跨多次回绕。仅采集尾部序列，不能据此还原窗口全部报文。读数时停止发包，读前后同流包数不一致即拒绝快照。
- Python FVG 的 3×16 输入为 IP 长度除以 1500、相邻时差相对中位数的对数变换和长度一阶差分除以 1500。有效包不足 16 个时尾部补零。采用正交归一化二维 FFT，取前 9 列幅值，共 27 维，附加对数包数、平均长度、长度标准差。时差相对化会丢失绝对速率信息。
- 单类模型以正常样本的逐维中位数与 MAD 构造尺度归一化距离，以独立正常校准集的 99% 分位为阈值。经确认的正常样本误报率超过 10% 才触发更新。以新正常样本重估中心、尺度与阈值，更换模型前保留旧模型。重新拟合可能遗忘历史分布，生产部署需额外验证。所有数值均为实验设定。
- traffic.py 使用随机载荷，未集成 QUIC 或真实攻击流量。UDP 校验和为 0，IP 校验和有效。每帧在 R4 上串行等待完全相同的回包。发送端日志中有合成真值，线上没有异常字段。此实验只做检测，没有把异常分数映射成队列优先级。

## 部署和复测

在交换机全新专用目录中放入 mazu.p4、build.sh、start_idle.sh、read_hw.py。先独立构建，仅在已获独占时段且设备空闲时启动。启动脚本不停止其他程序，不执行 make install，要求驱动和大页已就绪。重复测试请新建结果目录以免覆盖旧快照。

```bash
export BUILD_DIR="$PWD/build"
bash build.sh
bash start_idle.sh
work=$PWD
cd /root/bf-sde-9.10.0 && source ./set_sde.bash
cd "$work"
python3 -B read_hw.py --enable > baseline.json
```

--enable 仅在确认 5/0 为 dev 164 且尚未配置时新增 10G 无 FEC 端口。以后运行 python3 -B read_hw.py 只读。每次采集后必须等 BFRT 读取完毕再发下一轮。

在 R4 使用 Python 3.8 和 NumPy，示例为第 1 轮。

```bash
sudo python3 -B traffic.py --iface enp101s0f1 --seed 801 --mode normal --seconds 1 --packets 16 > tx1.json
```

轮次 j 为 1..18，种子为 800+j，结束后在交换机执行 python3 -B read_hw.py > win1.json，按 j 改文件名，最后再读一次 final.json。将所有快照和发送记录放入同一目录。快照间有静止读数间隙，指定秒数指实际发送窗口。

| 轮次 | 模式 | 用途 |
|---|---|---|
| 1–8 | normal | 80 个正常向量训练 |
| 9–12 | normal | 40 个正常向量校准 |
| 13–15 | mixed | 测试，流 2、7 大小交替，流 5、9 持续大包 |
| 16 | drift | 模拟新正常业务，确认误报并触发更新 |
| 17 | drift | 更新校准 |
| 18 | drift | 新旧模型在未参与更新的窗口对比 |

第 14 轮每流 20 包，其他轮为 16 包。第 15 轮 120 秒，其他轮 1 秒。短窗口用于快速验证，不能与生产检测时间直接对比。误报反馈由合成真值模拟，更新在快照上按时间顺序回放，并非线上自动获取用户反馈。

## 在验证包中离线核验

在解压后的 mazu 目录执行。verify.py 只读并核对逐流记录。完整训练命令 python3 -B mazu.py 结果目录 会写入 model.json、updated.json、report.json，重训时建议先复制结果目录。

```bash
python3 -B -m unittest -v test_mazu
python3 -B verify.py
python3 -B mazu.py ../mazu_results --predict model win14 win15
cat ../mazu_results/win14.json ../mazu_results/win15.json | python3 -B agent.py ../mazu_results/model.json
```

agent.py 只接收按顺序排列的 BFRT 单行 JSON，首行建立基线，后续每行输出每个活跃流的分数和告警。切换模型可用 updated.json 重新启动并提供基线。交换机冷启动后必须重新建立基线。

## 第二次更新与可选扩展

第一轮更新后第 18 轮仍有 4/10 误报，因此追加了第 19–33 轮。保持 drift、每流 16 帧、1 秒、种子 800+j。第 33 轮后再取 end.json。第 19–26 轮提供 80 个新正常向量，第 27–30 轮 40 个用于校准，第 31–33 轮 30 个用于比较。使用 python3 -B refine.py 结果目录 重算，输出 updated2.json、round2.json；原始模型和第一次更新模型不覆盖。

可选保留多个经确认的正常业务分布。向 agent.py 依次传入 model.json 和 updated2.json，即可使用每个模型分数与自身阈值之比的最小值，大于 1 才告警。python3 -B profiles.py 结果目录 重放新旧分布。双模型扩大正常接受范围，也可能漏掉更多异常。此功能属于实验扩展，回放结果没有独立泛化验证。详细结果见 HARDWARE.md。
