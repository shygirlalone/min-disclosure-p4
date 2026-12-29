import time,sys,struct,socket,subprocess,select,json,re
from pathlib import Path
sys.path[:0]=['/home/zju/r4kit/week6','/home/zju/r4kit/week5/equal_v1_compiled']
import replay,measure_latency as ml
from tools import md_policy as policy
from proto.action_label import ActionLabel
from proto.timebase import ms_to_ticks
iface='enp101s0f1'
mac=bytes.fromhex('0c42a17ab391')
assert Path('/sys/class/net/'+iface+'/address').read_text().strip().replace(':','')==mac.hex()
assert Path('/sys/class/net/'+iface+'/device/infiniband/mlx5_1').exists()
assert Path('/sys/class/net/'+iface+'/carrier').read_text().strip()=='1'
replay.ETH=mac+mac
m=sys.argv[1]
md=m in ('min_disc','full','periodic')
x=dict(remaining_bytes=160000,deadline_ms=1,weight=1,capacity_bps=1000000000,loss_ratio=0)
r=dict(queue_level=0,load_level=0,path_level=0)
def data(i):
 return ml.min_disc_frame(mac,i) if md else replay.packet('queue',m,0,1,3,i,i%255+1,242)
def label(i):
 if not md:return mac+bytes.fromhex('020000000001')+replay.label('queue',m,1,3,i)[12:]
 d=policy.parse_snapshot(json.dumps({'1':x}).encode())['1'] if m=='full' else x
 a=policy.decide(r,d)
 assert a==(2,0,3,0)
 code=policy.validity(r,d) if m=='min_disc' else 0
 return (mac+mac+b'\x44\x44'+ActionLabel(flow_id=1,context_id=1,function_id=2,priority=3,expiry=ms_to_ticks(50),sequence=i,validity_id=code).encode(False)).ljust(128,b'\0')
def stats():
 out=subprocess.check_output(['ethtool','-S',iface],text=True)
 return [int(re.search(r'\b'+k+r':\s*(\d+)',out)[1]) for k in ['tx_packets_phy','rx_packets_phy']]
sock=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(3));sock.bind((iface,3))
sock.setsockopt(socket.SOL_SOCKET,ml.SO_TIMESTAMPING,ml.TX_HARDWARE|ml.RX_HARDWARE|ml.RAW_HARDWARE)
poll=select.poll();poll.register(sock,select.POLLIN|select.POLLERR)
ctrl=socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x4444));ctrl.bind((iface,0))
base={'min_disc':1,'full':100000,'periodic':200000}.get(m,1)+int(sys.argv[2])
seq=base
def update():
 global seq
 if m!='plus':
  ctrl.send(label(seq));seq+=1
def measure(i):
 p=data(i);chip=[]
 def match(d):
  if md:
   if d[12:14]==b'\x55\x55':d=d[:12]+b'\x08\x00'+d[28:]
   if d[:38]!=p[:38] or d[54:]!=p[54:]:return False
   a,b=struct.unpack_from('!II',d,38)
   assert int.from_bytes(d[48:50],'big')==3,(a,b,d[48:50])
   chip.append((b-a)%2**32)
   return True
  if d[:50]!=p[:50]:return False
  v=replay.PROBE.unpack_from(d,42)
  assert v[9:11]==(3,3),v
  chip.append((v[6]-v[5])%2**32)
  return True
 t,u=ml.sample(sock,poll,p,match)
 return [i,t,u,*chip]
update();time.sleep(.002)
for i in range(10):print('probe',measure(i),flush=True)
if sys.argv[3]=='probe':sys.exit()
lat=[]
for group in range(10):
 update()
 start=time.monotonic()
 for i in range(110):
  time.sleep(max(0,start+i*.002-time.monotonic()))
  if md and i%(5 if m=='periodic' else 20)==0:update()
  row=measure(1000+group*110+i)
  if i>=10:lat.append([group,*row])

print("lat",json.dumps(lat),flush=True)
if m=="min_disc":
 from proto.ctx_report import CtxReport
 for fid in range(2,12):
  pkt=bytearray(data(3000+fid))
  struct.pack_into("!H",pkt,34,40000+fid)
  struct.pack_into("!H",pkt,50,0)
  struct.pack_into("!H",pkt,50,ml.internet_checksum(pkt[26:34]+struct.pack("!BBH",0,6,len(pkt)-34)+pkt[34:]))
  pkt=bytes(pkt)
  report=[]
  def capture(d):
   if d[12:14]!=bytes.fromhex("5555") or d[-12:]!=pkt[-12:]:return False
   report.append(CtxReport.decode(d[14:28],strict=False).to_dict())
   return True
  t,u=ml.sample(sock,poll,pkt,capture)
  rep=report[0]
  assert rep["flow_id"]==fid
  begin=time.perf_counter_ns()
  fn,act,pri,port=policy.decide(rep,x)
  mask=policy.validity(rep,x)
  elapsed=time.perf_counter_ns()-begin
  assert pri==3,rep
  tag=(mac+mac+bytes.fromhex("4444")+ActionLabel(flow_id=fid,context_id=rep["context_id"],sequence=1,function_id=fn,priority=pri,expiry=ms_to_ticks(50),validity_id=mask).encode(False)).ljust(128,bytes(1))
  sock.send(tag)
  def confirm(d):
   return d[-12:]==pkt[-12:] and d[12:14]==bytes.fromhex("0800") and int.from_bytes(d[48:50],"big")==pri
  t2,u2=ml.sample(sock,poll,pkt,confirm)
  print("feedback",fid,t,u,elapsed,t2,u2,flush=True)
