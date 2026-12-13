# Week4 系统联调

沿用 Week3 的 P4 协议和授权表。控制面保存授权原件与服务器回执，服务器保存收到的授权和联调事件。私有需求文件只在服务器上使用。

## 本地测试

```bash
python -m unittest -v tools.test_week4
```

UDP 回环用真实数据报检查合同与回执在两端保存。动作测试把两个合法的状态包交给 agent，以接收日志和编码后的标签检验模型及更新路径。模拟输入得到 `context 1 / priority 3 → context 2 / priority 6 → context 2 / priority 1`，最后一步只改服务器需求。

## Tofino 验收

使用已通过 Week3 验证的 P4 构建。按 [Week3 步骤](10-week3-contract.md) 接线和注册 flow 1，装入允许优先级 1 和 3 的示例合同。部署时一起复制 `tools/` 和 `proto/`。实验用初始状态设置为 `--th-queue 16 --th-load 16 --th-path 1 --path-avail 0`，保持队列和负载量化默认值为 0，便于控制结果。

| 步骤 | 操作与验收 |
|---|---|
| 1. 权限与回执 | 服务器先运行 `md_contract.py receive received.json`（带 Week3 的地址参数），控制面运行 `md_contract.py send contract.json --server-ip "$SERVER_MGMT_IP" --receipt receipt.json`。确认服务器落盘，控制面原合同保留并新增 SHA-256 对应的回执文件。 |
| 2. 状态上报 | 启动下方 agent，向注册五元组打流。在 `week4.jsonl` 确认 `report_received`、flow ID、context ID 和三项等级。 |
| 3. 模型计算 | 使用 `tools/demand.example.json`。队列与负载等级为 0、路径等级为 0 时，模型预期输出优先级 3。核对 `label_sent` 的动作和 context ID。 |
| 4. 动作部署 | 在标签有效期内继续发送同一已登记流的数据包。查询 ingress 缓存确认优先级为 3，并按下方方法读取实际出队计数。比较同等流量、无标签和有标签的计数增量。 |
| 5a. 需求变化 | 保持交换机状态不变，将 `remaining_bytes` 改为 55000，原子替换需求文件。无需新状态包，agent 应记下 `trigger=demand`、同一 context ID 和优先级 1。保持打流并核对缓存和队列 1。 |
| 5b. 网络变化 | 保持新需求，通过现有控制面将 `path_avail` 改为 15，显式保留其他三个阈值。继续打流应收到新 context ID。此时模型输出无动作，agent 发撤销包，检查缓存清零和队列 0 恢复。 |

```bash
cp tools/demand.example.json demand.json
sudo python3 -u tools/md_agent.py --iface "$DATA_IFACE" --contract received.json \
  --demand demand.json --events week4.jsonl --expiry-ms 1500 --verbose
```

`--demand` 启用简化模型，带宽和需求速率统一用 bit/s。路径等级除以 15 得到可用路径比例。需求变化时用当前流最近一次上报重新计算，重启后需先收到上报。无动作或动作不在合同内时，已授权的流只发撤销。模型不持续刷新未变化标签，有效期满后恢复默认行为。

授权回执表示原 JSON 已通过校验并保存。回执来源依赖现有可信管理网，SHA-256 用于匹配这次下发内容。

## 五项验收清单（一页对照）

| # | 任务 | 命令 | 期望 | 证据 |
|---|---|---|---|---|
| 1 | 权限发送 + 双方落盘 | 服务器 `md_contract.py receive received.json`；控制面 `send contract.json --receipt receipt.json` | 服务器收到并保存；控制面生成回执（SHA-256） | `received.json` / `receipt.json` / 回执日志 |
| 2 | 状态上报 + 服务器监测 | agent `--events week4.jsonl`，打流 | 出现 `report_received`，含 flow/context/q/l/p | `week4.jsonl` |
| 3 | 模型输入输出 | `python3 tools/md_policy_selftest.py` | 11 项全部 PASS（含边界/单调） | 自检表格（stdout 或 `--json`） |
| 4 | 动作部署 + 规则正确 | 观测版构建 + `md_ctl --dump-queue` | 期望队列号包数增加（如队列 3 +100） | `week4_egress_queue` 前后差值 |
| 5 | 状态/需求变化后更新 | 改 `demand.json`（服务器）或 `--path-avail`（控制面） | 需求变化：同 context 新优先级；网络变化：新 context → 撤销 → 缓存清零 | `week4.jsonl` 的 `trigger` + 寄存器 dump |

补充工具（2026-12-13 加，已在真机验证）：

- 模型自检 `md_policy_selftest.py`：交换机上跑出 11 项 PASS（空闲/拥塞/断链/权重 0/需求变化/上限/重传/单调）。
- 观测版 + `--dump-queue`：R4（5/0，dev 164，10G）手工发 500 个 flow 1 报文，
  `week4_egress_queue` 读到 `{0: 500}`，与发送量一致。


- `tools/md_policy_selftest.py`：模型自检，逐条打印 `u / c / level / action` 与 PASS/FAIL，作为第 3 项证据。
- `tools/make_observe_p4.py`：自动生成观测版 P4（只加宏，不改原文件），避免手工复制漏宏。
- `md_ctl --dump-queue`：一条命令读 `week4_egress_queue` 的出队编号包数，替代手敲 bfrt。

## 实际出队计数

在 `p4/` 内生成临时 P4 源文件，第一行添加 `#define MD_WEEK4_QUEUE_OBSERVE`，接着复制 `min_disc.p4` 的内容。继续用 `min_disc` 作为程序名编译。打开该宏后，flow 1 每次在 egress 流水线处理时，会按硬件提供的 `eg_intr_md.egress_qid` 累加包数。通过 BFRT 从硬件读取 `pipe.MyEgress.week4_egress_queue` 的 `$COUNTER_SPEC_PKTS`，以 `$COUNTER_INDEX` 取实际出队编号。每一轮记录累计值并计算差值。

## 2026-12-12 真机结果

Tofino 端口 5/0（dev port 164）完成同一注册流的回环测试。默认编译和观测版编译均为 0 错误、5 条警告，警告包含此前记录的 ingress deparser 初始化提示。管理网真实 UDP 下发和回执通过，服务器保存合同，控制面保存原合同和对应回执。服务器记录了两份真实状态上报，队列和负载等级均为 0，路径等级由控制面从 0 改为 15。

| 阶段 | 上报与动作 | 实际出队增量 |
|---|---|---|
| 基线 | 无标签，缓存为空 | 队列 0 增加 100 |
| 首次计算 | context 1，模型输出优先级 3，缓存读回 3 | 队列 3 增加 100，另有 1 个先行触发包经队列 0 |
| 服务器需求变化 | 余量从 160000 字节改为 55000 字节，沿用 context 1，缓存读回优先级 1 | 队列 1 增加 100 |
| 网络状态变化 | 路径等级恢复为 15，context 2 上报触发撤销，标签和优先级缓存清零 | 队列 0 增加 100，另有 1 个先行触发包经队列 1 |

最终硬件累计计数为队列 0 有 201 个、队列 1 有 101 个、队列 3 有 100 个。网络状态变化由控制面调整路径等级触发，本次没有注入拥塞。首次验收基于 `6953b4d`。合入远端 `0c985b9` 后重新编译观测版，复跑管理网合同收发及四组出队测试，结果与上表一致。
