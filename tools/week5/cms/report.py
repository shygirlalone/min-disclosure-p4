"""Generate a standalone Chinese report with per-collision lookup."""
import json,csv
from pathlib import Path
d=Path(__file__).resolve().parent.parent/'cms_results'
rows=json.loads((d/'summary.json').read_text())
errors=list(csv.DictReader((d/'errors.csv').open(encoding='utf-8-sig')))
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>双 CM Sketch · 真机实验</title>
<style>
*{box-sizing:border-box}body{background:#f2f5f8;color:#152c40;font:15px/1.65 'Microsoft Yahei',sans-serif;margin:0}main{max-width:1150px;margin:auto;padding:36px 20px}h1{font-size:30px;margin:4px 0}small{color:#09665f;font-weight:700;letter-spacing:1px}button{cursor:pointer;color:#27445d;background:white;border:1px solid #ccd8e3;border-radius:7px;padding:10px 17px;margin:3px;font:inherit}button[aria-pressed=true]{background:#155d60;color:white}section{background:white;border-radius:12px;border:1px solid #dfe6ed;margin:18px 0;padding:20px;overflow:auto}h2{font-size:19px;margin:0 0 8px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}th,td{text-align:right;padding:9px;border-bottom:1px solid #e8eef4}th{font-size:13px;color:#466076}th:first-child,td:first-child{text-align:left}p{color:#496178}b{color:#075857}i{display:inline-block;height:9px;background:#dc8335;margin-right:8px}tr:hover{background:#f4f9fa}#details{max-height:350px;overflow:auto}#details th{position:sticky;top:0;background:white}footer{color:#496178}
</style>
<main><small>TOFINO-1　/　R4　·　CASE 01</small>
<h1>双 CM Sketch 流量测量</h1>
<p>10 条流　·　两张 3 × 32 表　·　256 个配对哈希种子　·　每个方法、每个场景 2,560 次逐流估计</p>
<div id="buttons"></div>
<section><h2>包数估计</h2><p id="note"></p><div id="counts"></div>
<p>每个数据包更新三行，估计值取对应三个桶的最小增量。橙色条表示高估次数，所有场景比例尺相同。间隔 CV 为入口包间隔标准差除以均值，再跨种子取中位数。</p></section>
<section><h2>重流识别</h2><div id="heavy"></div><p>阈值为每轮 200 包中的 30 包。均匀场景没有真实重流，召回率与 F1 不适用。没有预测正例时精确率也不适用。</p></section>
<section><h2>逐流高估记录</h2><div id="details"></div><p>预估值取三行最小值。种子相同可对应到同一组哈希映射。完整数据见 flows.csv。</p></section>
<footer><b>结果适用范围</b>　同一测量流水线中，min_disc 用动作标签，PLUS 用扩展 PCF，二者传递相同的冲突优化分组。Sidekick 使用哈希分流，Mazu 按历史窗口异常分数排序。固定 4/6 只按流号分组。实验比较这些分流适配，不能据此推断完整协议的性能排名。</footer>
</main><script>
const rows=ROWS,errors=ERRORS,labels=['均匀 · 稳定','均匀 · 突发','偏斜 · 稳定','偏斜 · 突发'],keys=['uniform_stable','uniform_burst','skew_stable','skew_burst'];
const el=id=>document.getElementById(id);
function table(id,headers,items){el(id).innerHTML='<table><thead><tr>'+headers.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+items.map(line=>'<tr>'+line.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'}
const pct=x=>x===null?'—':(100*x).toFixed(3)+'%', pretty=x=>x==='fixed46'?'固定 4/6':x;
function draw(i){
 Array.from(el('buttons').children).forEach((b,j)=>b.setAttribute('aria-pressed',j===i));
 let a=rows.filter(x=>x.shape===keys[i]),m=Math.max(1,...rows.map(x=>x.over));
 el('note').textContent=(i<2?'各流均为 20 包。':'前两条流为 100 包、60 包，另 8 条流各 5 包。')+(i%2?'每 2 毫秒集中发送 20 包。':'目标每 100 微秒发送 1 包。');
 table('counts',['方案','高估次数','准确计数比例','平均绝对误差 / 包','平均相对误差','最大高估 / 包','间隔 CV'],a.map(x=>[pretty(x.method),'<i style="width:'+x.over*90/m+'px"></i>'+x.over,pct(x.exact),x.MAE.toFixed(4),pct(x.MRE),x.max_over,x.median_gap_cv.toFixed(3)]));
 table('heavy',['方案','TP','FP','TN','FN','ACC','Precision','Recall','F1'],a.map(x=>[pretty(x.method),x.TP,x.FP,x.TN,x.FN,...[x.ACC,x.precision,x.recall,x.F1].map(pct)]));
 table('details',['方案','种子','流号','表号','第 1 行','第 2 行','第 3 行','真值','估计','高估'],errors.filter(x=>x.shape===keys[i]).map(x=>[pretty(x.method),x.seed,x.flow,x.bank,x.row0,x.row1,x.row2,x.truth,x.estimate,x.err]));
}
labels.forEach((name,i)=>{let b=document.createElement('button');b.textContent=name;b.onclick=()=>draw(i);el('buttons').append(b)});draw(0)
</script></html>"""
(d/'report.html').write_text(html.replace('ROWS',json.dumps(rows)).replace('ERRORS',json.dumps(errors)),encoding='utf8')
