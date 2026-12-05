# Week3 服务器授权与交换机核查

控制面管理员用同一份 JSON 给交换机装表，再通过 UDP 把权限发给指定服务器。服务器 agent 按流和动作参数检查候选动作。交换机独立核查标签来源、流和动作，命中授权才写缓存。普通数据包沿用原来的处理路径。

## 单服务器、单流演示

部署时把 `tools/` 和 `proto/` 一起复制到目标主机，保留两者的同级目录结构。

1. 用 [示例合同](../tools/contract.example.json) 创建 `contract.json`。填入服务器数据网卡的 MAC 和该网卡所接的 Tofino ingress dev port。流 ID 对应流配置文件中的行序号，从 1 开始。示例只允许 flow 1 下发优先级 1/3，或重定向到 dev port 172。每个动作按 `[function_id, action_id, priority, egress_port]` 填写。
2. 用 BF-SDE 编译并冷启动新版 `min_disc`。在交换机执行下面的装表命令，替换示例变量。授权表默认为拒绝，合同应在打流前安装。本原型只支持冷启动后配置一份合同。变更合同或流映射时，冷启动再装表，以清除旧缓存和授权。

   ```bash
   python3 tools/md_ctl.py --server-ip "$REPORT_IP" --flows-file tools/flows10.json \
     --contract contract.json --th-queue 0 --th-load 16 --th-path 0 --path-avail 15
   ```

3. 在服务器管理网启动接收工具，再从控制面主机发送与装表相同的授权文件。控制面可以由另一台主机模拟，UDP 默认端口为 45555。

   ```bash
   # 服务器
   python3 tools/md_contract.py receive received.json --bind-ip "$SERVER_MGMT_IP" \
     --controller-ip "$CONTROLLER_IP"
   # 模拟控制面主机
   python3 tools/md_contract.py send contract.json --server-ip "$SERVER_MGMT_IP"
   ```

4. 在服务器启动 agent，然后发送与 flow 1 映射一致的测试流量。示例策略会选择优先级 3，agent 默认先发送同流的 REVOKE，再发送标签。

   ```bash
   sudo python3 tools/md_agent.py --iface "$DATA_IFACE" --contract received.json --q-th 0 --verbose
   ```

   预期控制面读到 flow 1 的优先级缓存为 3。若让 agent 的授权文件只允许优先级 1，同样的候选动作应在发送前被跳过。

## 上机验证（2026-12-04）

- BF-SDE 9.10 编译通过，0 个错误、5 条警告，其中一条涉及 ingress deparser 初始化。
- 控制面通过管理网发送 UDP 合同，服务器收到并加载。授权表为空时，flow 1 的优先级标签未写入缓存。装入 4 条授权表项后，重新触发上报，交换机读回 `PRIORITY_SET` 和优先级 `3`。
- 验证范围到单流标签缓存写入，实际队列调度效果待验证。
- Python 工具复用 `proto/` 后，使用同一 P4 构建复测。管理网合同收发正常，空表时 flow 1 缓存保持为零，装表后读回 `PRIORITY_SET` 和优先级 `3`。

## 上机验证（2026-12-05，端到端）

测试床：R7（`enp101s0f1`，MAC `0c:42:a1:7a:c6:09`）↔ Tofino-1（19/0），BF-SDE 9.10。

| 步骤 | 结果 |
|---|---|
| 编译 | 0 error / 5 warning（与 12-04 一致） |
| 合同申请与签发 | `md_contract.py serve` + `request` 正常，服务器收到 `validity_s/quota/update_rate` |
| 上报 | `tcpdump` 抓到 10 帧 `0x5555`，`flow=1, q=0,l=0,p=15, ctx=1` |
| agent 决策 | `flow=1 -> func=2 pri=3`；flow 2–10 因合同未授权被跳过（符合预期） |
| 判决 | `reg_ctx_last=1 / reg_ver=1 / reg_rep_ver=1`（翻转一次，上报一次） |
| **授权标签写入** | `reg_ing_lbl 槽1 = 0x01000002`、`reg_ing_pri 槽1 = 3` ✅ |
| **越权标签丢弃** | 手工发 `PRIORITY_SET(5)`（合同只允许 1/3）：清空后发 100 条，缓存仍为 0 ✅ |
| **端口移除后复验** | 合同 key 去掉 `ingress_port` 后，走完整 agent 链路：`reg_ing_lbl[1]=0x01000002`、`reg_ing_pri[1]=3` ✅ |
| **非法功能丢弃** | 合同只允许 `func=2/3/6`，手工发 `func=4`（ECN_MARK）：`reset-ing` 后发 10 条，缓存仍为 0 ✅ |

### 端口问题：已解决（2026-12-05）

- 现象：合同表 key 里的 `ig_intr_md.ingress_port` 与 `pm show` 的 `D_P` 列**不一致**
  （19/0 显示 `D_P=20`，20 与 148 都匹配不上），导致标签帧到了交换机却被默认拒绝。
- 处理：**把 `ingress_port` 从合同表 key 里去掉**，改为 9 元组
  `(srcMac, switch_id, version, msg_type, flow_id, function_id, action_id, priority, egress_port)`。
  语义上来源身份由源 MAC 表达，物理端口本就不该进合同；改完端到端一次通过。
- 曾尝试的调试寄存器 `reg_dbg_port` 与 `md_ctl --contract-ports` 已移除，避免留死代码。
- 剩余注意：标签 `expiry` 合法区间 `0..0x7FFF`；`0xFFFF` 表示永不过期。
  `tools/md_agent.py` 的 `ms_to_ticks` 上限已修为 `0x7FFF`（旧值 `0xFFFE` 会落到非法区间）。

### 待验证：qid 的实际调度效果（2026-12-05 未完成）

- 现状：`PRIORITY_SET(3)` 已写进 `reg_ing_pri[1]`，但**没有验证包真的进了 3 号队列**。
- 本测试床（单口环回、10G、200pps）不会产生队列积压，`tf1.tm.counter.queue` 的
  watermark/usage 全为 0，无法据此判断。
- 需要的受控实验：① TM 队列配置为 strict priority；② 造两条竞争流制造积压；
  ③ 读 `tf1.tm.counter.queue`（键 `pg_id/pg_queue`，字段 drop_count_packets/usage_cells/watermark_cells）
  或直接测两种优先级下的时延差。需独占设备，单独排一轮。

## 权限边界


- 交换机以物理入口 dev port 和源 MAC 识别实验室服务器。UDP 的控制面来源也按 IP 校验。部署假设管理网可信、数据入口专用，当前没有密码学身份认证。
- 授权匹配（精确白名单）包含：源 MAC、协议版本、消息类型、交换机 ID、流 ID、功能 ID、
  动作 ID、优先级、出口端口。REVOKE 仅限合同内流。
  拒绝发生在 ingress，进入任何标签缓存写入之前。
- 已实测的越权类型：① 合同为空；② 优先级超上限（`priority=5`，合同只到 3）；
  ③ 功能未授权（`function_id=4`，合同只允许 2/3/6）。三者缓存均保持 0。
- 本版覆盖任务书的权限发送和来源、功能核查。服务器自主申请、合同到期、上下文授权、流量配额和标签更新限速留待后续。标签有效期继续走现有协议。

## 补充实现（2026-12-05）：主动申请 / 有效期 / 配额 / 更新频率

原版只做「控制面推合同 + 交换机核对」。以下四项补在 Python 侧，**不改 P4、不占 stage**。

### 1. 服务器主动申请（request / serve）

```bash
# 控制面：按策略签发（policy 决定允许的功能、优先级上限、有效期、配额、频率）
python3 tools/md_contract.py serve tools/contract.policy.example.json --bind-ip "$CTRL_IP"

# 服务器：发申请，收到裁剪后的合同
python3 tools/md_contract.py request tools/contract.request.example.json \
    granted.json --controller-ip "$CTRL_IP"
```

- 请求只需要 `server_mac` + `flows`（想要的动作）；
- 控制面按 `servers[mac]` 查策略，**求交集**：功能不在 `functions` 里的丢弃、`PRIORITY_SET` 优先级超过 `max_priority` 的丢弃；
- 一个允许的动作都不剩 → 拒绝，不签发；
- `ingress_port` 由策略决定，服务器不能自选。

### 2. 合同有效期 / 配额 / 更新频率（agent 侧）

合同里三个可选字段，缺省即不限制：

```json
{"validity_s": 300, "quota": 5000, "update_rate": 2000}
```

| 字段 | 语义 | 超限行为 |
|---|---|---|
| `validity_s` | 从 agent 加载时刻起算的有效期 | 到期后**停止发送**并退出 |
| `quota` | 允许发送的标签总条数 | 用完后跳过，不再发 |
| `update_rate` | 每秒最多发多少条（滑动 1 秒窗口） | 超频的包被跳过 |

被拦时会打印 `[agent] limit hit (expired|quota|rate)`（`--verbose` 下带流号）。

> 为什么放 agent 侧：交换机侧做配额/令牌桶需要额外寄存器 + stage（当前 12 级已满）。
> 论文里如实写「有效期/配额/频率由服务器自律，交换机强制来源、流、功能与动作参数」。

### 3. 复验清单

| # | 操作 | 期望 |
|---|---|---|
| 1 | 空授权表打流 | 缓存不写（已有记录） |
| 2 | 装合同后打流 | 读回 `PRIORITY_SET` + 优先级 3（已有记录） |
| 3 | 合同只允许 `priority=1`，agent 候选 3 | agent 打印 skip，缓存不更新 |
| 4 | 合同允许 `PRIORITY(1)`，却手工发 `PRIORITY(3)` | 交换机 10 元组不匹配 → 丢 |
| 5 | `validity_s=5`，打流 10 秒 | 约 5 秒后 agent 停止并退出 |
| 6 | `quota=100`，持续打流 | 第 101 条起被跳过 |
| 7 | `update_rate=10`，高速打流 | 每秒最多 10 条标签 |

用例 3/4 是「双保险」的关键：3 证明服务器守规矩，4 证明交换机不信服务器。
