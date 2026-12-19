# Sidekick 硬件实验版

实现范围为 NSDI 2024 Sidekick 的 quACK 反馈、缺包恢复与发送端补发。原始仓库 https://github.com/ygina/sidekick ，解码器 https://github.com/ygina/quack/tree/5f6df04d70c9cadf4cb7bcaa89cc8ebc4af913b5 。

## 复用范围

vendor 下的四份 Rust 源文件来自锁定提交，保留 MIT 许可证。build_rust.py 在 rust_build 内制作构建副本，移除不需要的 serde 派生，用作者的 inv() 即时计算逆元，替代 once_cell 的预计算表。bridge.rs 调用作者 PowerSumQuackU32 的 insert、sub_assign 和 decode_with_log。Rust 解码和 Python 独立实现互相验证。构建不需要 Cargo 联网或系统安装。P4、实验线格式、快照触发和重传脚本为本项目实现。未使用作者的完整 quiche/curl 传输栈。

## 硬件映射与限制

- 单口回环、IPv4 无选项、无分片、UDP 目的端口 44445、UDP 校验和 0。实验帧 128 字节，不含 FCS。24 字节实验头按大端 !HBBHHIIII 排列，顺序为 0x534b、操作、流号、标识、批次、计数、一次和、二次和、最后标识。操作 0 更新并原样返回，1 请求读取，2 表示交换机已填入反馈。
- 10 个流，每个窗口内 ID 唯一且为 1..256。gen.py 生成 256 项平方表，避免流水线内乘法。四组独立 32 位寄存器按流、按 pipe 累加。批次仅用于回包关联。每窗口前后各查询一次，按 2^32 取差。窗口内最大平方和为 5625216，低于作者的素数 4294967291，所以窗口差分等于该范围内的原算法结果。最后标识直接取末次观测值。不要混用同流并发窗口、重复标识或跨 pipe 路径。
- 阈值 t=2。先在发送日志保留全部标识，对指定标识不发首包来模拟其在 PEP 前丢失。硬件独立返回看到的集合摘要。发送端只用日志和摘要解码，缺失 1 或 2 个时补发并再查硬件，超过 2 个报告 over_capacity。该设计没有真实链路拥塞、QUIC 加密、原生推送式反馈、拥塞窗口联动或 QUIC 重传策略。不能把它描述成完整论文复现。

## 复现

Linux/R4 的 sidekick 目录内执行。普通离线模式无第三方 Python 依赖，真机验收使用 Rust。

```bash
TMPDIR=$PWD python3 -B build_rust.py
python3 -B -m unittest -v test_sidekick
python3 -B sidekick.py --rust --suite
```

交换机使用全新的独占目录，复制 sidekick.p4、squares.p4、build.sh、start_idle.sh、read_hw.py。只在设备空闲且有专属时段时加载，非实验流量会丢弃。启动脚本不停止已有进程，不执行 make install。运行前保证 SDE 大页和驱动就绪。

```bash
export BUILD_DIR="$PWD/build"
bash build.sh
bash start_idle.sh
work=$PWD
cd /root/bf-sde-9.10.0 && source ./set_sde.bash
cd "$work"
python3 -B read_hw.py --enable
```

--enable 仅在映射为 dev 164 且不存在配置时新增 5/0，10G 无 FEC。不带参数只读。确认网卡载波后在 R4 执行以下三项，每项后可在交换机执行 python3 -B read_hw.py。若想重做全量记录，在独立冷启动后分别保存启动、功能测试结束、时延测试结束的快照。

```bash
sudo python3 -B sidekick.py --iface enp101s0f1 --rust --count 5 --loss 2,4
sudo python3 -B sidekick.py --iface enp101s0f1 --rust --suite
sudo python3 -B bench.py --iface enp101s0f1 --samples 100
```

## 本次真机结果

使用 BF-SDE 9.10.0 和 R4 Python 3.8、rustc 1.65。编译 0 错误 3 警告，两条解析器展开、一条 ingress deparser 临时字段可能未初始化。正常回环帧均核对内容。未穷举畸形报文。metrics.json 记录 SRAM 14、TCAM 0、Map RAM 10、逻辑表 14；估算入口 79 周期、出口 168 周期。包括观测计数和回环逻辑，没有扣除空转发基线。

验证版压缩包解压后运行 python3 -B sidekick/verify.py，校验同级 sidekick_results。smoke.jsonl 与 live.jsonl 合计 16 窗口、994 帧，含无缺包、单缺包、双缺包、逆序、超容量和 256 个 ID 边界。bench.jsonl 每轮模拟一个缺包，49 个初发帧、1 个补发帧、3 个快照帧，5 次预热和 100 次正式样本共 5565 帧。合计 6559 帧全部经 q0，与 BFRT 各流寄存器及出队计数一致。

| 指标（微秒） | 中位数 | P95 | P99 |
|---|---:|---:|---:|
| 快照查询往返 | 14.832 | 16.201 | 20.144 |
| Python 调用 Rust 解码 | 13.039 | 19.132 | 29.758 |
| 反馈 recvfrom 返回至首个补发 send 返回 | 26.765 | 36.722 | 43.247 |

P95、P99 使用最近秩。最后一项包含解析、差分、FFI、构造报文与提交发送，不含反馈等待和补发后的链路时延。以上为串行回环测试，不能等同于交换机单向流水线时延或作者原生 Rust 微基准。
