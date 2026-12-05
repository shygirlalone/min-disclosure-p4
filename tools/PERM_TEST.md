# 贡献 3 上机测试手册：权限许可证 + 交换机授权检查

> 目标：验证「控制面发许可证 → 服务器按许可证发动作 → 交换机按来源+功能核对，越权丢包」。

## 0. 改了哪些文件

| 文件 | 作用 |
|---|---|
| `p4/include/headers.p4` | 加 `TYPE_PERMIT=0x7777` 常量（仅文档用，交换机不解析该包） |
| `p4/min_disc.p4` | ingress 新增 `auth_check` 表（key = **源 MAC + function_id**）+ 未授权 `drop_ctl=1` |
| `tools/perm_proto.py` | 许可证 24B 编解码（含 CRC16） |
| `tools/perm_ctl.py` | 控制面：写 `auth_check` 表 + UDP 发许可证 |
| `tools/perm.json` | 授权策略示例（R7 的 MAC，只允许 func=6） |
| `tools/md_agent.py` | 服务器侧：监听许可证、发送前自查 |

**默认拒绝**：P4 表没装任何条目时，**所有标签都会被丢**。所以上机顺序必须是
「先 perm_ctl 装表 → 再打流」，否则会看到“agent 发了但交换机没反应”。

---

## 1. 编译（交换机）

```bash
cd /root/bf-sde-9.10.0/build_md
source /root/bf-sde-9.10.0/set_sde.bash
touch /root/bf-sde-9.10.0/p4learn/min_disc/min_disc.p4
make -j4 min_disc 2>&1 | tee /tmp/build_perm.log | tail -20
grep -nE "Number of ERRORs|supports up to|error:" /tmp/build_perm.log | head
```

- `Number of ERRORs: 0` → 继续
- **若报 `supports up to 12 stages, using 13`**：说明授权表多占了一级。
  降级方案：把 `auth_check` 的 key 合并进现有 `ing_label_func` 表
  （key 改成 `(srcAddr, function_id)`），不新增 stage。告诉我，我改。
- 若报 `ig_dprsr_md.drop_ctl` 不存在：改成 `ig_tm_md.ucast_egress_port = 0` 之外的办法，
  或去掉“真丢包”只保留“不写缓存”，也告诉我。

## 2. 部署（三跳）

```bash
# Windows -> R7: tools/{perm_proto.py, perm_ctl.py, perm.json, md_agent.py}
# R7 -> 交换机
cd /home/r7/min_disc
md5sum perm_proto.py perm_ctl.py perm.json md_agent.py
scp -P 2222 perm_proto.py perm_ctl.py perm.json tooyum@192.168.123.196:/home/tooyum/

# 交换机
cp -f /home/tooyum/perm_proto.py /home/tooyum/perm_ctl.py /home/tooyum/perm.json \
      /root/bf-sde-9.10.0/p4learn/min_disc/
chmod 644 /root/bf-sde-9.10.0/p4learn/min_disc/perm_*.py /root/bf-sde-9.10.0/p4learn/min_disc/perm.json
```

> `perm_ctl.py` 和 `perm_proto.py` 必须在同一目录（前者 import 后者）。
> `md_agent.py` 在 R7 上也要和 `perm_proto.py` 放同一目录。

## 3. 装表 + 发许可证

```bash
# R7 先起 agent（它会监听 udp/9999 收许可证）
sudo python3 /home/r7/min_disc/md_agent.py --iface enp101s0f1 --mode measure \
     --require-permit --verbose

# 交换机：装 auth_check + 发许可证给 R7（server 填 R7 的管理 IP）
cd /root/bf-sde-9.10.0/p4learn/min_disc
python3 perm_ctl.py --policy perm.json --server <R7_IP>:9999
```

R7 终端应打印：

```
[agent] 收到许可证 funcs=[6] validity=300s quota=0
```

## 4. 测试用例

| # | 操作 | 期望 |
|---|---|---|
| 1 | **不装表**，直接打流 | 交换机侧 `reg_ing_lbl` 全 0（标签被丢），cms 计数不变 |
| 2 | `perm_ctl` 装表（func=6）后，`--mode measure` 打流 | 10 条流 cms0/cms1 各 499，和之前一致 |
| 3 | 把 agent 改成 `--mode priority`（发 func=2） | 交换机丢包：`reg_ing_lbl` 不更新、cms 不变；P4 侧无计数器可看时以“无效果”为准 |
| 4 | 撤销：`perm_ctl --revoke` 后再发 func=6 | 同样无效果 |
| 5 | 伪造：换一台机器（MAC 不同）发同样的标签 | 被丢（表里没有该 MAC） |

**验证命令**（交换机）：

```bash
python3 md_ctl.py --server-ip 192.168.10.1 --dump-regs      # reg_ing_lbl 是否被写
python3 md_ctl.py --server-ip 192.168.10.1 --dump-cms       # cms 是否增长
```

判据：**用例 2 有数、用例 1/3/4/5 都无变化**，就说明授权链路生效。

## 5. 已知限制（写论文时如实写）

1. **来源用 MAC**：可伪造。要更强需绑定 `ig_intr_md.ingress_port`（物理口），
   多口服务器会麻烦；论文里可写“MAC + 端口绑定，二者取交集”。
2. **只做了 subject + function**：完整 contract 的 quota / update rate / flow scope / priority 上限
   属于贡献 3 的完整版，本周任务不要求（见 `md/08` 周任务范围）。
3. **许可证通道是 UDP（管理网）**：不在数据面，所以不占 stage；真实部署可换成
   gRPC / TLS 通道。
