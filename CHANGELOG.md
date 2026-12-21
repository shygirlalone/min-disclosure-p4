# 更新日志

## Week6 — 对比方案复现与性能测量

- 2026-12-21 移植 md_bits 有效期判断，完成授权动作更新、撤销、过期、状态上报和回环时延测试。核对 Week5 归档二进制哈希，完成双 CMS 和优先级调度共十套独立构建的硬件测量。[同任务对比](tools/week6/README.md#同一任务下的独立构建对比)
- 2026-12-21 缩短入口动作和出口上报路径，默认版 11 Stage、中位时延 1446 ns。观测版实测 500 帧按 Q0 → Q3 → Q1 → Q0 → Q0 出队，撤销清空标签，路径变化触发新版本上报。[Week6 对比与验收](tools/week6/README.md#缩短路径版真机验收)
- 2026-12-20 精简判决表和标签槽位映射，真机验证 Q3 → Q1 → Q0，每轮 100 帧。256 字节、500 包/秒复测中位时延 1497 ns，默认版 SRAM 63、VLIW 32、TCAM 9。[六组实测对比](tools/week6/README.md#独立原型单包时延与硬件资源)
- 核验 Mazu 实验版的代码和 33 轮真机记录。复算 Case 2 真机首包的最大、最小、平均与中位时延，汇总三套独立原型的七项 MAU 资源。[Week6 记录](tools/week6/README.md)
- 2026-12-19 在 Tofino 上用 256 字节帧、目标速率 500 包/秒逐一测量 PLUS、Sidekick、Mazu 独立原型。每套统计 1,000 个网卡硬件时间戳样本，记录最大、最小、平均和中位时延，并保存原始数据与复算脚本。[独立原型真机测量](tools/week6/README.md#独立原型单包时延与硬件资源)
- 合并 min_disc 的入口优先级和目标端口寄存器。真机确认更新及撤销后实际出队 Q3 → Q1 → Q0，并用相同帧长和速率复测原版与合并版，记录四项时延和七项资源。[合并前后对比](tools/week6/README.md#min_disc-动作寄存器合并前后)

## 2026-12-12 — Week4 Tofino 真机验收

- 管理网实测授权与回执在两端落盘。服务器收到真实状态上报，模型生成优先级 3，交换机读回对应标签缓存。
- 验收版按硬件实际出队编号统计 flow 1。基线、初始动作、需求变化、路径恢复四组各发 100 个包，分别走队列 0、3、1、0。
- 修改服务器需求时沿用 context 1，优先级从 3 更新为 1。控制面恢复路径等级后，context 2 触发撤销，交换机缓存清零。两次网络上报由先行包触发，计数明细见 [Week4 真机记录](md/11-week4-integration.md)。
- 合入远端合同更新后重编并复测，管理网回执、缓存和出队计数均与首次验收一致。

## 2026-12-11 — Week4 系统联调

- 授权增加可选的接收回执。服务器校验并落盘后发送回执，控制面可保存对应记录。
- agent 接入简化动作模型，支持保存状态与动作事件，在新状态包到达或本地需求变化时重新计算。新增模型输入示例、联调用例和 Tofino 验收步骤。
- 交换机被其他实验占用，Week4 真机队列执行及动作更新待验收。

## 2026-12-04 — Week3 合同授权与上机验证

- `41dd929` 实现静态合同下发。控制面通过 UDP 向指定服务器发送授权，服务器按流和动作参数过滤候选标签。Tofino ingress 在写标签缓存前检查入口端口、源 MAC、流 ID、消息类型和动作参数，默认拒绝。
- `0b85a25` 将 Python 工具的报文编解码、时间换算和协议常量统一到 `proto/`。脚本入口保持不变，部署时需同时复制 `tools/` 和 `proto/`。
- BF-SDE 9.10 编译通过（0 个错误、5 条警告）。首次上机及重构后复测均确认 UDP 合同收发正常。空授权表时 flow 1 的标签缓存保持为零，装入 4 条授权表项后读回 `PRIORITY_SET` 和优先级 `3`。
- 实际队列调度效果待验证。服务器自主申请、合同到期、上下文授权、配额和更新限速留待后续。[复现步骤与验证范围](md/10-week3-contract.md)

## 2026-11-22 — 单流闭环工具修正

- `ac2bf91` 同步 Python 上报编解码中的 `pkt_seq`，并将旧脚本传入的队列和负载禁用值 `255` 转为 `16`。
- `dea1a0d` 跳过未登记流上报，允许配置重定向端口，并将 `reg_pkt_seq` 纳入清零和查询。

## 2026-10-31 — 同步远端：每流包序号 + 阈值禁用值修复

### 1. 数据面：每流包序号（小邹提交 `72277b3`）

- `p4/min_disc.p4` 新增 `reg_pkt_seq`（16 槽 × 32 位）与 `pktseq_ra`，每个
  IPv4+TCP 包在 egress 执行一次 `+1`，结果写进 `ctx_report._rsv1`
  （低 16 位）。**帧长与线格式不变。**
- `tools/md_agent.py`：报告解码把 `rsv1` 改名 `pkt_seq`，下发标签的
  `sequence` 改为回填该值。
- ⚠️ 计数**不受 flow 登记 / expiry / 是否上报门控**：未登记流落到 slot 0，
  所有未登记流量共用该槽。与两个直接索引计数器同属待修的 P0 问题。
- ✅ 2026-10-31 上机编译通过：0 error / 5 warning（与基线相同的 5 条
  parser 警告）；`reg_pkt_seq` 与 `reg_rep_ver` 同处 **egress stage 9**，
  命名表的 stage 范围与 10-30 基线一致（ingress 0–6 / egress 0–10），
  未新增流水级。

### 2. 控制面：阈值禁用值 255 → 16（小邹提交 `55fc775`）

- `verdict_map` 用 8 位减法判 `0..15` / `≥16`，所以 `th = 16` 才是禁用值；
  写 `255` 会得到 `level - 255 ≡ level + 1`，对 level 0–14 恒违规。
- `md_ctl.py` 的默认值/help 改为 16。本次补充：显式传
  `--th-queue 255` / `--th-load 255` 时告警并按 16 处理，兼容旧脚本。
- 之前运行实例的 `reg_cfg = 0x0F00FF03`（`th_load = 255`）正是这个 bug，
  下一轮测试应写 `th_load = 16`。

### 3. 本次同步修复（本地）

- `README.md`：示例 `--th-load 255` → `16`，阈值语义同步说明回绕问题。
- `proto/ctx_report.py`：新增 `pkt_seq` 字段；`encode()` 写入该字段，
  `decode(strict=True)` 不再要求 `_rsv1 == 0`（`_rsv0` 仍必须为 0）；
  `to_dict()` / `__repr__` 同步。
- `proto/constants.py`：`CTX_REPORT_LAYOUT` 中 `_rsv1` 加复用说明（字段名不变，
  仍与 `headers.p4` 对齐）。
- `md/01-protocol-spec.md`：字段表更新为 `pkt_seq`；补充门控条件与
  `sequence` 当前不承担防重放的说明；新增 v0.4-rev2 变更记录。
- `md_ctl.py`：上述 255 兜底。

### 4. 仍待验证

- 运行时验证 `pkt_seq` 是否按预期递增（寄存器 dump / 抓 0x5555 报告）。
  本次编译**未 `make install`**；不过交换机当前安装的 `min_disc`（小邹
  2026-10-31 16:23 安装）的 `bf-rt.json` md5 与新编译一致
  （`c29a4b5a92f7d0921aaeeacf629346b2`），已包含 `reg_pkt_seq`。
- 计数器/包序号的 flow 与 expiry 门控（P0）。
- `qid` 是否在 TM 真正生效（读每队列计数）。

---

## 2026-10-30 — 采纳小邹的 Week2 改版

### 1. 数据面采纳

- `p4/min_disc.p4`：**采用你的版本**（md5 `ef23c0c7…`），包含优先级寄存器、
  两个直接索引计数器、REVOKE 补清、量化表去 `const entries`、默认值。
- `p4/include/headers.p4`：**没有直接覆盖**，用的是合并版。
  原因：你的 headers 基于旧的 5-bit 打包 `CFG_*`，而工作区已在 D28 改为字节对齐
  （`cfg[7:0]=th_queue`、`[15:8]=th_load`、`[23:16]=th_path`、`[31:24]=path_avail`，
  禁用值 `CFG_TH_DISABLED=16`）。直接覆盖会让控制面 `cfg_word()` 全部错位。
  合并版保留工作区的 `CFG_*`，只插入你新增的 6 个 metadata 字段：
  `ing_pri / ing_pri_word / ing_cms_i0 / ing_cms_cnt / ing_act / ing_act_word`。
  **已验证合并版与你的原版编译出的 `bf-rt.json` md5 相同（`179a513e…`），控制面 API 无差异。**
- `p4/include/parsers.p4`：未改。

### 2. 负载量化方向修正（V-2）

`egress_intrinsic_metadata_t.deq_timedelta` 是**入队→出队的排队时延（ns）**，
不是相邻出队间隔（BF-SDE `tofino1_base.p4:255` 明确写了）。
所以「间隔越短负载越高」的降序桶是反的——空闲时会上报 `load_level=15`（实测 `q=1 l=15`）。

- 现在：**边界升序 → 等级升序**，时延越大等级越高。
- 量化表已无 `const entries`，方向完全由控制面 `md_ctl --l-bounds` 决定；
  `write_buckets()` 里的 `reverse` 参数已删除。
- `min_disc.p4` 里对应注释已同步改正。

### 3. 控制面工具修改（`tools/`，不在本仓库）

- `md_ctl.py`
  - `--l-bounds` 改为升序语义，删除 `reverse`；
  - 写 bounds 前先清空旧 range 条目（`--keep-buckets` 可跳过），避免重叠区间命中不确定；
  - 修复单独 `--dump` 时 `reg`/`key` 未定义导致的 NameError；
  - 新增 `--reset-ing`：清 `reg_ing_lbl/dl/flow/port/pri` 与两个计数器。
- `make_flows_pcap.py`
  - 更正过时说明：flow_id 由控制面 `flows10.json` 指定（1..10），
    sketch 下标 = `flow_id[4:0]`；当前是 2 × 1 × 32 直接索引计数器；
    `equal` 是当前模式，`calib` 仅保留兼容旧实验。

### 4. 编译结果（交换机，BF-SDE 9.10.0）

| 版本 | 结果 | MAU stage（ingress / egress） |
|---|---|---|
| Week1 基线 | 0 error / 5 warning | 0–8 / 0–10 |
| 你的原版 | 0 error / 5 warning | 0–6 / 0–10 |
| 合并 headers 版 | 0 error / 5 warning | 0–6 / 0–10 |

- 你文档里「12 stage 通过」不准确：ingress 实际只用到 7 个 stage（0–6），egress 用满 11 个（0–10）。
- 编译时注意：先 `export PATH=$SDE_INSTALL/bin:$PATH`，否则 cmake 报 `P4C-NOTFOUND`；
  报错后删 `CMakeCache.txt` / `CMakeFiles` 重跑 cmake 即可。

### 5. 交换机侧变更（2026-10-30）

- 用独立程序名 `md_test` 编译安装，**未覆盖** `install/share/tofinopd/min_disc/`。
- ⚠️ `make install` 会**顺带覆盖** `install/share/p4/targets/tofino/min_disc.conf`，
  已用 `p4learn/build_min_disc/.../min_disc.conf` 还原。
  以后装新程序名务必检查这个 conf。
- `md_test` 的 switchd 启动后、运行时验证（量化表 / 5+5 计数 / 寄存器 dump）开始前，
  设备被另一个登录的 `bf_switchd -p cmsketch` 占用，验证**尚未完成**。

### 6. 仍待处理

- **计数器未按流/有效期门控**：计数动作在 `ing_dl_ra.execute` / `ing_expired_decide`
  之前执行，未登记流、过期流、普通转发流量都会被计数。
- **ingress 动作仍未绑定 context**：qid/端口只受 `expiry` 约束（你文档坑 #5 也提到）。
- **qid 是否在 TM 真正生效**未验证（需要读每队列计数）。
- 术语修正：`reg_ing_cms*` 是**直接索引计数器**，不是 Count-Min Sketch，
  论文里不要写 CMS 的精度保证。
