from pathlib import Path
import csv,html
R=Path(__file__).resolve().parent
with (R/'audit.csv').open(encoding='utf-8-sig') as f: data={r['target']:r for r in csv.DictReader(f)}
def value(r,k):return int(r[k])
def pair(r,k):return r['ingress_'+k]+' / '+r['egress_'+k]
def sign(v):return f'{v:+d}' if v else '0'
def show(r,k):return r[k]+' <small>'+sign(int(r['delta_'+k]))+'</small>'
def table(prefix,title,desc,methods):
    rr=[data[prefix+'_'+m] for m in methods]
    cap=max(value(r,'cycles_sum') for r in rr)
    result='<section><h2>'+title+'</h2><p>'+desc+'</p><div><table><thead><tr><th>程序</th><th>SRAM</th><th>TCAM</th><th>Map RAM</th><th>逻辑表</th><th>阶段 入 / 出</th><th>周期 入 / 出</th><th>合计周期</th></tr></thead><tbody>'
    for i,(m,r) in enumerate(zip(methods,rr)):
        result+='<tr><th>'+m+'</th>'+''.join('<td>'+show(r,k)+'</td>' for k in ('srams','tcams','map_rams','logical_tables'))
        result+='<td>'+pair(r,'stages')+'</td><td>'+pair(r,'cycles')+'</td><td>'+show(r,'cycles_sum')+f'<i style="width:{100*value(r,"cycles_sum")/cap:.1f}%"></i></td></tr>'
    return result+'</tbody></table></div></section>'
page="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Week5 · Tofino 编译结果</title>
<style>
*{box-sizing:border-box}body{background:#f3f6f9;margin:0;color:#15344b;font:15px/1.6 "Segoe UI","Microsoft Yahei",sans-serif}main{max-width:1160px;margin:auto;padding:28px}header{background:#10344b;color:white;border-radius:14px;padding:26px 30px}header p{color:#d7edf6}h1{font-size:27px;margin:6px 0}p{margin:6px 0 15px;color:#476276}section{margin:18px 0;padding:20px 24px;background:white;border:1px solid #d9e5eb;border-radius:13px;break-inside:avoid}h2{margin:0;font-size:20px}div{overflow:auto}table{width:100%;font-variant-numeric:tabular-nums;border-collapse:collapse;white-space:nowrap}td,th{text-align:right;padding:8px;border-bottom:1px solid #e4ebf0}th:first-child{text-align:left}thead{color:#466072;background:#f0f5f9;font-size:14px}tbody tr:first-child{background:#f1faf7}small{color:#577087;display:inline-block;min-width:26px}i{display:block;height:3px;background:#10857a;border-radius:3px;float:none;margin:3px 0 0 auto}td:last-child{min-width:110px;font-weight:650}header b{color:#71e4cd;letter-spacing:1.5px}a{color:#00695c}@media print{main{padding:0}section{padding:10px}body{font-size:12px}td,th{padding:4px}header{color:black;background:white}header p{color:black}}
</style><main><header><b>WEEK 5　/　TOFINO-1　 ·　9.10.0　 /　2026-12-20</b><h1>独立编译对比　·　硬件资源与处理周期</h1><p>16 个目标均有独立编译记录。每组首行为基线，小字为相对该行的差值。条形长度仅在组内比较。</p></header>"""
names=['common','min_disc','plus','sidekick','mazu']
page+=table('eq_cms','01　双 CM Sketch 测量','相同的流查找、选表结果、三行计数和探测头。common 从探测头直接取选表值。',names)
page+=table('eq_queue','02　优先级调度','相同的流查找、Q0 / Q3 请求和显式回退。未配置交换机队列或测量拥塞恢复。',names)
page+=table('md','03　完整 min_disc 观测版消融','expiry 改输入合法性判断，delta 用 15 个互斥掩码判断过期，bits 同时采用前两项，packed 复用参数寄存器，combined 组合三项。',['original','expiry','delta','bits','packed','combined'])
page+='<section><h2>读表说明</h2><p>SRAM、TCAM 和 Map RAM 分别以物理块计。阶段数取表分配报告，周期和取编译器 MAU 入口与出口之和，不代表真机纳秒时延。前两组只统一任务执行，Sidekick、Mazu 使用实验控制接口，min_disc 未包含完整合同和状态上报。第三组单独比较。未做加载、打流或行为验收。</p>'
page+='<p>警告共 '+str(sum(int(r['warnings']) for r in data.values()))+' 条（跨版本累计），详见各目标编译日志。<br>在解压目录内可打开 <a href="audit.csv">完整指标与校验记录</a>。</p></section></main></html>'
(R/'report.html').write_text(page,encoding='utf8')
