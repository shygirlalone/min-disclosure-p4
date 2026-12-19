# Week5 PLUS 单口回环实验

已通过 R4、Tofino-1、BF-SDE 9.10.0 的 5/0 单口回环测试。仅在独占测试窗口加载。本程序把匹配报文从入端口原样发回，其他流量全部丢弃，包括 ARP。不要在生产链路或共享测试期间启动。实测结果见 HARDWARE.md。

## 实现范围

vendor 保留 MAMI PyPLUSPacket 6d51fa646801a58ca31adf6c13c6dab530e901fb 的原始 Python 文件与 BSD 许可。plus.py 直接调用其构造、序列化和解析接口。plus.p4 为独立 TNA 移植。协议参考 https://github.com/mami-project/PyPLUSPacket 和 https://dl.ifip.org/db/conf/cnsm/cnsm2017/1570374339.pdf 。

- 无 VLAN、IPv4 IHL=5、无分片、UDP 目的端口 44444。Magic 0xd8007ff、L/R/S/X、64 位 CAT、32 位 PSN/PSE。仅接受 CAT 1..10 与非零 PSN。正常输入要求 IP、UDP 长度正确，交换机只做最小长度检查，不校验校验和。
- X=0 基本头 20 字节，默认 qid 0。X=1 仅支持自定义 PCF 42 07 QQ（十六进制），类型 0x42，长度 1，完整性位 3，QQ 为 0..7。完整性位只表示覆盖范围，代码没有生成认证标签。优先级映射属于本实验，不能归为原论文的调度算法。
- PSE=0 记录请求 PSN 与入口时间戳低 32 位，PSE 非零记录回显序号与入口时间戳。每个 CAT、每个 pipe 只保留最后一对，要求同 pipe、单未决请求、序号不复用且间隔小于一个回绕周期。停止打流后配对。脚本生成的是模拟请求和回显，载荷为填充字节，不包含完整 QUIC 或加密栈。
- host_loop_ns 包含主机调度、收发、链路和交换机。pair_gap_ticks 是两次入端口观测间隔，包含用户态构造回显时间。两者都不能作为硬件流水线单向时延。PCAP 和默认演示使用合成时间。硬件资源含计数器，比较各方案时统一观测配置。

## 本地或 R4（Python 3.7+）

```bash
cd plus
python3 -B -m unittest -v test_plus
(cd vendor/pluspacket && python3 -B -m unittest tests)
python3 plus.py --count 1 --priority 3
python3 plus.py --replay q3.pcap
python3 plus.py --count 250 --priority 3 --pcap generated.pcap
```

## 交换机独立构建

将 plus.p4、build.sh 和 read_hw.py 复制到交换机专用临时目录，进入该目录后执行以下命令。

```bash
bash build.sh
```

本次采用独立目录加载，未安装到共享 SDE。确认编译成功、已获得独占测试时段且设备空闲后，才执行以下命令。在上述临时工作目录运行，并将 build 指向实际构建目录。加载会替换原流水线。

```bash
work=$PWD
cd /root/bf-sde-9.10.0 && source ./set_sde.bash
cd "$work"
build=${BUILD_DIR:-$SDE/build_week5_plus}
export LD_LIBRARY_PATH=/usr/local/lib:$SDE_INSTALL/lib:$LD_LIBRARY_PATH
p="$build/week5_plus/tofino"
rel=$(realpath --relative-to="$SDE_INSTALL" "$p")
if ! ps -eo comm | grep -q '^bf_switchd' && test -s "$p/pipe/tofino.bin"; then
  sed "s|share/tofinopd/week5_plus|$rel|g" "$p/week5_plus.conf" > local.conf &&
  "$SDE_INSTALL/bin/bf_switchd" --install-dir "$SDE_INSTALL" --conf-file "$work/local.conf" --init-mode=cold --server-listen-local-only --status-port 7777 --background
fi
```

通过 bfshell 的 ucli 核对 pm show。Week4 记录为 R4 接 5/0、dev 164、10G，按实际接线、FEC 与现网配置核实后启用对应端口。无需额外写流表。另开交换机 shell，source 同一 set_sde.bash 后运行 python3 /实际目录/read_hw.py，分别留存基线、第一轮、第二轮的输出。

## R4 验收

```bash
ip link show enp101s0f1
sudo python3 plus/plus.py --iface enp101s0f1 --count 250 > basic.jsonl
# 在交换机读取第一轮快照后再执行第二轮
sudo python3 plus/plus.py --iface enp101s0f1 --count 250 --start 501 --priority 3 > q3.jsonl
```

每轮 250 对、500 帧，默认每帧 128 字节不含 FCS，按 10 个 CAT 轮换。脚本逐帧等待完全相同的返回帧，超时即报错。预期每轮每个 CAT 增加 50 包，第一轮队列 0 增加 500，第二轮队列 3 增加 500。以硬件差值为准，若 qid 不一致检查 TM 队列映射。回放文件使用示例 MAC，真机请用 --iface 自动读取本机 MAC。
