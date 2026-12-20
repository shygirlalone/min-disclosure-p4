from pathlib import Path
import csv
root=Path(__file__).resolve().parent
with (root/'audit.csv').open(encoding='utf-8-sig') as f:rows={r['target']:r for r in csv.DictReader(f)}
doc=['# Week5 · 三组独立编译对比','', '2026-12-20 · Tofino-1 · SDE 9.10.0。经 R4 只在新建实验目录做独立构建。最终以每个成功构建的源码哈希和运行编号为准，没有安装、加载、修改转发或发包。','']
for pre,title,order in [('eq_cms','Case1 双 CM Sketch','common min_disc plus sidekick mazu'),('eq_queue','Case2 优先级调度','common min_disc plus sidekick mazu'),('md','完整 min_disc Week4 观测版消融','original expiry delta bits packed combined')]:
 doc+=['## '+title,'','|目标|SRAM|TCAM|Map RAM|逻辑表|阶段 入/出|周期 入/出|周期和|ΔSRAM|Δ周期|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 for n in order.split():
    r=rows[pre+'_'+n]
    doc.append(('|'+n+'|{srams}|{tcams}|{map_rams}|{logical_tables}|{ingress_stages}/{egress_stages}|{ingress_cycles}/{egress_cycles}|{cycles_sum}|{delta_srams}|{delta_cycles_sum}|').format(**r))
 doc+=['']
doc+=['''## 结果解读

- 前两组的 common 直接回放动作，含解析、流识别、测量或队列动作以及测试元数据。增量为各自编译总量减同组 common；表合并和布局重排会影响差值。资源单位为物理块和逻辑表 ID，阶段为表分配数。周期来自 metrics.json 中 mau.latency 的两个方向之和，不包含完整交换机路径，不换算成实测时延。
- 双 CMS 组中，min_disc 相比 PLUS、Sidekick、Mazu 分别少 8、7、8 块 SRAM，少 23、46、74 周期。调度组分别少 7、7、8 块 SRAM，少 22、22、45 周期。前两组 TCAM 均为零。上述结论限于固定选表或队列请求下的适配程序。
- min_disc 只承担本任务需要的标签、缓存、执行。PLUS 保留协议观测，Sidekick 维护幂和，Mazu 记录特征。后两者的动作接口为实验扩展。此处不统计主机计算、信号传输和端到端效果。不能把任务版相对 75 块的差额称为优化收益，也不能把完整协议和任务版本放在一张表排名。
- 优先考虑验证 md_bits。它与原版同为 481 周期，TCAM 从 12 降到 8，SRAM 从 75 降到 73，逻辑表增加 2 个。若逻辑表更紧张，md_delta 不增加逻辑表或周期，节省 2 块 TCAM。
- 完整组合版相对原版节约 4 块 SRAM、4 块 TCAM、2 块 Map RAM，周期和增加 21，逻辑表数不变。出口仍占 12 级。剩余 8 块 TCAM 中 6 块来自量化与判决，2 块来自入口和出口的过期前缀表。单独参数复用导致 ing_expired_decide 从 2 块变 1 块，体现编译重排，不能把各组收益相加。

## 编译修复与限制

1. 将多个表调用或条件与表调用的组合改为逐层命中判断。为额外解析器元数据显式赋初值。
2. PLUS 完整 64 位 CAT 与流键放进同一 exact 表。控制帧 48 位源 MAC 放进 allowed 表，避免网关宽度超限。未截短标识或删除检查。
3. 有效期入口合法性和出口合法性采用高位与特殊值判断。过期复合条件超出硬件限制，md_delta、md_bits、md_combined 改用 valid 加 15 个按最高置位区分的互斥掩码，精确覆盖 1 至 32767。离线穷举校验边界。md_packed、md_combined 复用互斥动作参数，旧的 reg_ing_pri 读取接口需适配。
4. 10 个任务目标各有 3 条警告，6 个完整观测目标各有 5 条。解析循环展开提示、入口反解析临时字段初始化警告，完整观测版另有两条元数据初始化警告。无硬件运行验收，后续需验证实际出队、控制撤销、过期边界、流隔离、报文正确性与处理时延。

## 复核入口

报告原件放在 reports/目标名/目标名/tofino/pipe/logs 下，编译日志为 reports/目标名/compile.log。audit.csv 保存批次、源码和二进制 SHA-256、报告摘要与运行号，包中未附硬件二进制文件。reports/sources 是根据哈希核对后汇集的编译输入。以 Python 3.9+ 在解压目录执行以下命令，无需联网。

```text
python -B verify_reports.py
python -B -m unittest -v test_equal test_reports
python -B summarize.py reports new_results.csv
```

详细设计见 README.md。历史失败尝试不计入最终统计。未打包登录助手或登录信息。''']
(root/'RESULTS.md').write_text('\n'.join(doc),encoding='utf8')
