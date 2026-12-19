"""Frozen experiment design. Seed and logical five-tuple determine row addresses."""
from hashlib import blake2s
from itertools import combinations
from pathlib import Path
import struct

NSEED = 256
FLOWS = tuple(range(1,11))
METHODS = ('min_disc','PLUS','Sidekick','Mazu')
SHAPES = ('uniform_stable','uniform_burst','skew_stable','skew_burst')
COUNTS = ((20,)*10, (100,60)+(5,)*8)


def hashes(seed,f):
    key = struct.pack("!BIIBHH",seed,0xc0000201,0xc0000202,17,40000+f,443)
    h = blake2s(key,person=b'CMS-v1').digest()
    return tuple(x & 31 for x in h[:3])+(h[3]&1,)


def split(seed):
    # Optimize only known key collisions. No traffic truth or test counts.
    indices=[hashes(seed,f) for f in FLOWS]
    conflicts=[(i,j,sum(1<<k for k in range(3) if a[k]==b[k]))
               for i,a in enumerate(indices) for j,b in enumerate(indices[:i])]
    conflicts=[t for t in conflicts if t[2]]
    def cost(left):
        masks=[0]*10
        pairs=0
        for i,j,bits in conflicts:
            if (i in left)==(j in left):
                masks[i]|=bits
                masks[j]|=bits
                pairs+=bin(bits).count('1')
        return masks.count(7),pairs
    left=min(combinations(range(10),4),key=cost)
    return [int(i not in left) for i in range(10)]


if __name__=='__main__':
    lines=[]
    for seed in range(NSEED):
        for f in FLOWS:
            x,y,z,default=hashes(seed,f)
            lines.append(f'            ({seed}, {40000+f}): place({x}, {y}, {z}, {default}, {f});\n')
    Path(__file__).with_name('indices.p4').write_bytes(''.join(lines).encode())
