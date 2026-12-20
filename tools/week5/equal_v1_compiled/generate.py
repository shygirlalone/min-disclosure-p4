"""Offline source generator. No network or deployment."""
from pathlib import Path
import re,hashlib,json
R=Path(__file__).resolve().parent
def load(n):return (R/'source'/n).read_text(encoding='utf-8-sig')
def between(s,a,b):return s[s.index(a):s.index(b,s.index(a))]
def replace(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)
def save(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(s.encode())
P=load('case2.p4')
C=load('cms.p4')
MA=load('mazu.p4')
PL=load('plus.p4')
METHODS=('min_disc','plus','sidekick','mazu','common')
ET={'min_disc':0x4444,'sidekick':0x4455,'mazu':0x4466}
def task(case,method):
    cms=case=='cms'
    mode=METHODS.index(method)
    cache=method in ET
    value=1 if cms else 3
    magic='0x4531' if cms else '0x4532'
    head=P[:P.index('    action set_square')]
    head=head.replace('// Action label layout from min_disc. 0x4466 is a lab controller write for Mazu.','// Lab command channel, not a full contract implementation.')
    head=head.replace('bit<16> pad;', 'bit<8> seed; bit<8> hint;')
    meta='bit<8> decision;'
    if cms:
        meta+=' bit<5> a; bit<5> b; bit<5> c;'
        head=head.replace('bit<32> qsq;', 'bit<32> qsq; bit<32> old0; bit<32> old1; bit<32> old2;')
    if method=='mazu':meta+=' bit<32> bytes_ip; bit<32> stamp; bit<32> previous; bit<8> idx;'
    if method=='plus':meta+=' bit<32> stamp;'
    head=replace(head,'struct metadata {','struct metadata {\n    '+meta)
    tail=P[P.index('control MyIngressDeparser'):]
    if method!='plus':
        head=head.replace(between(head,'header plus_t','struct headers'),'').replace('plus_t pl;','')
        head=replace(head,between(head,'        transition select(h.p.mode)','\n}\n\ncontrol MyIngress'),'        transition accept;\n    }')
        tail=tail.replace('pkt.emit(h.pl);','')
    labels='0x4444: label_pkt; 0x4466: label_pkt;'
    if cache:
        head=replace(head,labels,hex(ET[method])+': label_pkt;')
    else:
        head=head.replace(labels,'').replace(between(head,'header label_t','// Test metadata'),'').replace('label_t lab;','')
        head=head.replace(between(head,'    state label_pkt','    state probe'),'')
        tail=tail.replace('pkt.emit(h.lab);','')
    tables=''
    if cms:
        # Use the same frozen 256 seeds as Case1. Flow lookup also checks IPs.
        tables+=between(C,'    action place','    action set_square').replace('h.p.seed','h.p.seed').replace('bit<5> z, bit<1> d, bit<8> f','bit<5> z').replace('m.fallback=d; m.flow=f;','')
        tables+=between(C,'    Register<bit<32>, bit<6>>(64) reg_row0;','    apply {')
    control=''
    if cache:
        template=C if cms else P
        allow=between(template,'    action bind_slot','    Register<bit<32>, bit<8>>(16) reg_qnum')
        allow='\n'.join(l for l in allow.splitlines() if '(0x4466,' not in l)+'\n'
        allow=allow.replace('h.eth.etype: exact;', 'h.eth.src: exact; h.eth.etype: exact;').replace('(0x4444,','(0x020000000001, 0x4444,')
        tables+=allow.replace('0x4444',hex(ET[method])).replace('(32) choice','(16) choice')
        control="""if (h.lab.isValid()) {
                if (allowed.apply().hit) {
                    install.execute(m.slot);
                    dm.drop_ctl=0;
                }
            } else """
        decision='m.cached=lookup.execute(m.flow); m.decision=m.cached[7:0];'
    elif method=='plus':
        # Match all CAT bits and the registered tuple together in the exact table.
        head=replace(head,'h.udp.sport: exact;', 'h.udp.sport: exact; h.pl.cat: exact;')
        for f in range(1,11):
            head=replace(head,f'{40000+f}): index_flow({f});',f'{40000+f}, {f}): index_flow({f});')
        tables+=between(PL,'    Register<bit<32>, bit<8>>(16) last_psn;','    apply {')
        decision="""m.decision=h.pl.val;
                    m.stamp=pm.global_tstamp[31:0];
                    observations.count(m.flow);
                    if (h.pl.pse==0) {
                        save_psn.execute(m.flow); save_sent.execute(m.flow);
                    } else {
                        save_pse.execute(m.flow); save_echo.execute(m.flow);
                    }"""
    else:decision='m.decision=h.p.hint;'
    if method=='sidekick':
        tables+=between(P,'    action set_square','    action bind_slot')
        tables+=between(P,'    Register<bit<32>, bit<8>>(16) reg_qnum;','    apply {')
        decision+="""
                    m.val=(bit<32>)h.p.id;
                    h.p.qnum=inc_qnum.execute(m.flow);
                    h.p.qsum=inc_qsum.execute(m.flow);
                    h.p.qsq=inc_qsq.execute(m.flow);"""
    if method=='mazu':
        tables+=between(MA,'    Register<bit<32>, bit<8>>(16) reg_num;','    apply {')
        decision+='\n'+between(MA,'                m.bytes_ip =','            }\n        }\n    }\n}')
    checks=['flows.apply().hit']
    if cms:checks+=['addresses.apply().hit']
    if method=='sidekick':checks+=['squares.apply().hit']
    if method=='plus':
        checks.insert(0,'h.pl.isValid()')
        checks+=['h.pl.magic_flags==0xd8007ff1','h.pl.psn!=0',
                 'h.pl.kind=='+('0x43' if cms else '0x42'),
                 'h.pl.len_integrity==7',f'(h.pl.val==0 || h.pl.val=={value})']
    if method=='common':checks+=[f'(h.p.hint==0 || h.p.hint=={value})']
    execute="""
                    bit<6> i0=m.decision[0:0] ++ m.a;
                    bit<6> i1=m.decision[0:0] ++ m.b;
                    bit<6> i2=m.decision[0:0] ++ m.c;
                    h.p.old0=inc_row0.execute(i0);
                    h.p.old1=inc_row1.execute(i1);
                    h.p.old2=inc_row2.execute(i2);""" if cms else 'tm.qid=m.decision[4:0];'
    # Declare all indices at block entry for P4 front ends.
    decl='bit<6> i0; bit<6> i1; bit<6> i2;' if cms else ''
    execute=execute.replace('bit<6> ','')
    # SDE 9.10 requires one table application per expression.
    guard="\n                ".join("    "*i+"if ("+test+") {" for i,test in enumerate(checks))
    end_guard="\n                ".join("    "*i+"}" for i in reversed(range(len(checks))))
    body=f"""
    apply {{
        dm.drop_ctl=1;
        tm.ucast_egress_port=im.ingress_port;
        tm.qid=0;
        if (im.ingress_port==164 && pm.parser_err==0) {{
            {control}if (h.p.isValid() && h.p.magic=={magic} && h.p.mode=={mode}
                    && h.p.id!=0 && h.udp.csum==0) {{
                {guard}
                    {decl}
                    h.p.t_in=pm.global_tstamp[31:0];
                    {decision}
                    {execute}
                    h.p.requested=m.decision;
                    dm.drop_ctl=0;
                {end_guard}
            }}
        }}
    }}
}}
"""
    init=" ".join("m."+field+"=0;" for field in re.findall(r"bit<\d+> (\w+);",meta))
    return (head+tables+body+tail).replace("m.slot=0; transition", "m.slot=0; "+init+" transition")

def full(variant):
    s=load('min_disc.p4')
    if variant in ('expiry','delta','bits','combined'):
        for pre in ('ing_',''):
            for kind in ('expiry','delta'):
                if variant not in (kind,'bits','combined'):continue
                table=pre+('label_expiry' if kind=='expiry' else 'expired_decide')
                block=between(s,'    table '+table+' {','\n    }\n')+'\n    }\n'
                s=replace(s,block,'')
                action=pre+'exp_'
                if kind=='expiry':
                    code=f"""if (hdr.action_label.expiry[15:15]==0) {{ {action}ok(); }}
                    else if (hdr.action_label.expiry==16w0xffff) {{ {action}never(); }}
                    else {{ {action}bad(); }}"""
                else:
                    valid='meta.ing_valid' if pre else 'meta.label_valid'
                    delta='meta.'+pre+'ddead'
                    # One disjoint prefix per highest set bit below the sign bit.
                    # This avoids overlapping slices in a Tofino gateway expression.
                    rows='\n'.join(f'            (1w1, 16w0x{1<<k:04x} &&& 16w0x{(0xffff<<k)&65535:04x}) : {action}yes();' for k in range(15))
                    prefix=pre+'delta_prefix'
                    definition=f"""    table {prefix} {{
        key = {{ {valid} : exact; {delta} : ternary; }}
        actions = {{ {action}yes; {action}no; }}
        size = 16;
        const default_action = {action}no();
        const entries = {{
{rows}
        }}
    }}
"""
                    # Insert in the same control immediately after the no action.
                    start=s.index('    action '+action+'no(')
                    pos=s.index('}',start)+1
                    s=s[:pos]+'\n'+definition+s[pos:]
                    code=prefix+'.apply();'
                s=replace(s,table+'.apply();',code)
    if variant in ('packed','combined'):
        # Reuse port storage only for mutually exclusive priority/redirect.
        s=replace(s,between(s,'    // ---- reg_ing_pri：','    // ===================== 标签面'),'')
        s='\n'.join(l for l in s.splitlines() if not any(k in l for k in ('(16) reg_ing_pri;', 'ing_pri_wr_ra.execute','meta.ing_pri_word =','ing_pri_ra.execute')))+'\n'
        s=replace(s,'meta.ing_port_word = (bit<32>)hdr.action_label.egress_port;',"""if (hdr.action_label.function_id == FUNC_PRIORITY_SET) {
                                meta.ing_port_word = (bit<32>)hdr.action_label.priority;
                            } else {
                                meta.ing_port_word = (bit<32>)hdr.action_label.egress_port;
                            }""")
        s=replace(s,'bit<32> iport = ing_port_ra.execute(meta.slot);','bit<32> iport = ing_port_ra.execute(meta.slot);\n            meta.ing_pri = (bit<8>)iport;')
    return '#define MD_WEEK4_QUEUE_OBSERVE\n'+s

def main():
    out=R/'p4'
    plan={}
    for taskname in ('cms','queue'):
        for method in METHODS:
            plan['eq_'+taskname+'_'+method]=task(taskname,method)
    for variant in ('original','expiry','delta','bits','packed','combined'):
        plan['md_'+variant]=full(variant)
    for n,s in plan.items():save(out/(n+'.p4'),s)
    for n in ('headers','parsers'):save(out/'include'/(n+'.p4'),load('include/'+n+'.p4'))
    indices=re.sub(r', [01], \d+\);',');',load('indices.p4'))
    save(out/'indices.p4',indices)
    save(R/'targets.txt','\n'.join(plan)+'\n')
    save(R/'manifest.json',json.dumps({str(f.relative_to(R).as_posix()):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(out.rglob('*.p4'))},indent=2))
if __name__=='__main__':main()

