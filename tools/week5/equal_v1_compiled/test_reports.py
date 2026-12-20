"""Temporary synthetic fixtures only. No resource numbers from these tests are published."""
import json,tempfile,shutil,unittest
from summarize import R,collect,Path
class Reports(unittest.TestCase):
    def test_reject_unmatched(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            for n in ['targets.txt','manifest.json']:shutil.copy2(R/n,p/n)
            shutil.copytree(R/'p4',p/'sources')
            with self.assertRaises(FileNotFoundError):list(collect(p))
            for i,n in enumerate((R/'targets.txt').read_text().splitlines()):
                logs=p/n/n/'tofino/pipe/logs';logs.mkdir(parents=True)
                m={k:i for k in ('srams','tcams','map_rams','logical_tables','action_bus_bytes','exact_crossbar_bytes','ternary_crossbar_bytes')}
                m['latency']=[dict(gress=g,cycles=1) for g in ('ingress','egress')]
                (logs/'metrics.json').write_text(json.dumps(dict(target='tofino',compiler_version='9.10.0',program_name=n+'.p4',run_id=n,mau=m)))
                (logs/'mau.resources.log').write_text(n)
                (logs/'table_summary.log').write_text(f'Number of tables allocated: {i}\nNumber of stages for ingress table allocation: 1\nNumber of stages for egress table allocation: 1')
            rows=list(collect(p))
            self.assertEqual([r['delta_srams'] for r in rows],[-4,-3,-2,-1,0]*2+list(range(6)))
            (logs/'mau.resources.log').write_text('other')
            with self.assertRaises(ValueError):list(collect(p))
            (p/'sources/md_original.p4').write_bytes(b'changed')
            with self.assertRaises(ValueError):list(collect(p))

