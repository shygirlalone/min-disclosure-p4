import unittest,re,json,gzip,hashlib
from replay import *
from generate import full,task,load
from design import SHAPES

class Equal(unittest.TestCase):
    def test_build_sources(self):
        manifest=json.loads((R/'manifest.json').read_text())
        for p,h in manifest.items():
            self.assertEqual(hashlib.sha256((R/p).read_bytes()).hexdigest(),h)
        for n in (R/'targets.txt').read_text().splitlines():
            s=(R/'p4'/(n+'.p4')).read_text(encoding='utf8')
            if n.startswith('md_'):
                self.assertEqual(s,full(n[3:]))
                self.assertIn('#define MD_WEEK4_QUEUE_OBSERVE',s)
                self.assertEqual('table label_expiry {' in s,n[3:] in ('original','packed','delta'))
                self.assertEqual('table expired_decide {' in s,n[3:] in ('original','packed','expiry'))
                self.assertEqual('reg_ing_pri;' in s,n[3:] not in ('packed','combined'))
                self.assertIn('ing_label_type.apply();',s)
                self.assertIn('hdr.ctx_report._rsv1 = 16w0',s)
                continue
            _,case,m=n.split('_',2)
            self.assertEqual(s,task(case,m))
            for marker,flag in [('table squares',m=='sidekick'),('reg_length',m=='mazu'),('last_psn',m=='plus'),('table allowed',m in ET),('reg_row2',case=='cms'),('tm.qid=m.decision',case=='queue')]:
                self.assertEqual(marker in s,flag,(n,marker))
            self.assertEqual(s.count('index_flow('),11)
            self.assertIn('im.ingress_port==164',s)
            self.assertNotRegex(s,r'&&\s*\w+\.apply\(\)\.hit')
            if m=='plus':
                self.assertIn('h.pl.cat: exact;',s)
                for f in range(1,11):self.assertIn(f'{40000+f}, {f}): index_flow({f});',s)
            if m in ET:
                self.assertIn('h.eth.src: exact;',s)
                rules=re.findall(r'\(0x020000000001, (0x\w+), 0x11, (\d+), (\d+), (\d+)\): bind_slot\((\d+), (\d+)\);',s)
                self.assertEqual([(int(a,16),*map(int,vs)) for a,*vs in rules],[(ET[m],6 if case=='cms' else 2,f,v,f,v) for f in range(1,11) for v in (0,limit[case])])
            clean=re.sub(r'//.*','',s)
            self.assertEqual(clean.count('{'),clean.count('}'))
            self.assertEqual(clean.count('('),clean.count(')'))
            for h in ['p','pl','lab','ip','udp','eth']:
                used=set(re.findall(r'h\.'+h+r'\.(\w+)',clean))-{'isValid'}
                if not used:continue
                header={'p':'probe','pl':'plus','lab':'label'}.get(h,h)
                decl=re.search('header '+header+r'_t\s*\{([^}]*)\}',clean)[1]
                self.assertFalse(used-set(re.findall(r'>\s*(\w+);',decl)))
            self.assertEqual(sum(map(int,re.findall(r'bit<(\d+)>',re.search(r'header probe_t\s*\{([^}]*)\}',clean)[1]))),8*(PROBE.size+12*(case=='cms')))
    def test_indices(self):
        a=(R/'p4/indices.p4').read_text().splitlines()
        self.assertEqual(len(a),2560)
        for j,l in enumerate(a):
            seed,f=divmod(j,10)
            self.assertEqual(list(map(int,re.findall(r'\d+',l))),[seed,40001+f,*hashes(seed,f+1)[:3]])
    def test_prefix(self):
        for variant in ('delta','bits','combined'):
            for prefix in ('ing_',''):
                s=full(variant).split('table '+prefix+'delta_prefix {')[1].split('    }\n')[0]
                rules=[(int(a,16),int(b,16)) for a,b in re.findall(r'1w1, 16w0x([0-9a-f]+) &&& 16w0x([0-9a-f]+)',s)]
                self.assertEqual(len(rules),15)
                self.assertIn('const default_action = '+prefix+'exp_no();',s)
                self.assertEqual([sum(x&mask==val for val,mask in rules) for x in range(65536)], [0]+[1]*32767+[0]*32768)
    def test_expiry(self):
        for x in range(65536):
            old=x if x<=32767 else 32767 if x==65535 else None
            new=x if not x>>15 else 32767 if x==0xffff else None
            self.assertEqual(old,new)
            for v in (0,1):
                self.assertEqual(bool(v and 1<=x<=32767),bool(v and not x>>15 and x!=0))
    def test_packed(self):
        for port in range(256):
            for prio in range(256):
                for func in (2,3):
                    word=prio if func==2 else port
                    self.assertEqual((word&31) if func==2 else word,(prio&31) if func==2 else port)
    def test_inputs(self):
        for case in limit:
            for m in METHODS:
                ref=Reference(case,m)
                b=packet(case,m,0,1,0,0,1,480)
                for i in [26,30,36,42,44]:
                    bad=bytearray(b);bad[i]^=1
                    self.assertIsNone(ref.receive(bad,0))
                if m in ET:
                    cmd=label(case,m,1,limit[case],0)
                    for i in (6,12,14,18,20,21+5 if case=='queue' else 25):
                        bad=bytearray(cmd);bad[i]=255
                        self.assertIsNone(ref.receive(bad,0))
                    self.assertEqual(ref.cache[1],0)
                if m=='plus':
                    offset=94 if case=='cms' else 82
                    for i in (0,4,20,21,22):
                        bad=bytearray(b);bad[offset+i]=255
                        self.assertIsNone(ref.receive(bad,0))
    def test_replay(self):
        for case in limit:
            for seed in range(10):
                for shape in SHAPES:
                    expected=None
                    for m in METHODS:
                        ref=Reference(case,m)
                        rows=[]
                        for t,b,v in trace(case,m,seed,shape):
                            x=ref.receive(b,t)
                            if t is None:
                                self.assertEqual(x,{'ack':True});continue
                            self.assertEqual(x['requested'],v)
                            self.assertEqual(x['qid'],0 if case=='cms' else v)
                            if m=='sidekick':
                                n=ref.count[x['flow']]-1
                                self.assertEqual(x['prior'],[n,n*(n+1)//2,n*(n+1)*(2*n+1)//6])
                            rows.append((t,len(b),x['flow'],x['serial'],v,x['qid'],x.get('old')))
                        self.assertEqual(len(rows),200)
                        self.assertEqual(sum(ref.rows.values()),600 if case=='cms' else 0)
                        self.assertFalse(any(ref.cache))
                        if m=='mazu':self.assertEqual(len(ref.ring),sum(min(16,i) for i in ref.count.values()))
                        if expected is None:expected=rows
                        self.assertEqual(rows,expected)
    def test_vectors(self):
        for case in limit:
            for m in METHODS:
                ref=Reference(case,m)
                with gzip.open(R/'vectors'/(case+'_'+m+'.jsonl.gz'),'rt') as f:
                    records=list(map(json.loads,f))
                self.assertEqual(len(records),230 if m in ET else 200)
                for r in records:
                    self.assertEqual(ref.receive(bytes.fromhex(r['frame']),r['offset_ns']),r['expect'])
if __name__=='__main__':unittest.main()

