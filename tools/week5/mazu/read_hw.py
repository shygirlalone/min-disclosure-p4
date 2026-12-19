"""Switch-side BFRT inspection. Port changes require explicit --enable."""
import os,sys,json,time
base=os.environ['SDE_INSTALL']+'/lib/python3.7/site-packages'
sys.path[:0]=[base,base+'/tofino',base+'/tofino/bfrt_grpc']
import bfrt_grpc.client as gc
name='week5_mazu'
client=gc.ClientInterface(grpc_addr='localhost:50052',client_id=8,device_id=0)
try:
    info=client.bfrt_info_get(name)
    target=gc.Target(device_id=0,pipe_id=65535)
    def get(tbl,key,hw=True):
        return next(tbl.entry_get(target,[key],{'from_hw':hw},p4_name=name))[0].to_dict()
    h=info.table_get('$PORT_HDL_INFO')
    key=h.make_key([gc.KeyTuple('$CONN_ID',5),gc.KeyTuple('$CHNL_ID',0)])
    dev=get(h,key,False)['$DEV_PORT']
    if dev!=164:
        raise RuntimeError('unexpected port mapping')
    port=info.table_get('$PORT')
    key=port.make_key([gc.KeyTuple('$DEV_PORT',dev)])
    if '--enable' in sys.argv:
        existing=[k.to_dict()['$DEV_PORT']['value'] for d,k in port.entry_get(target,None,{'from_hw':False},p4_name=name)]
        if dev not in existing:
            data=port.make_data([gc.DataTuple('$SPEED',str_val='BF_SPEED_10G'),
                  gc.DataTuple('$FEC',str_val='BF_FEC_TYP_NONE'),gc.DataTuple('$PORT_ENABLE',bool_val=True)])
            port.entry_add(target,[key],[data],p4_name=name)
            time.sleep(4)
    def read(tbl,idx,kind,field):
        tab=info.table_get('pipe.'+tbl)
        d=get(tab,tab.make_key([gc.KeyTuple('$'+kind+'_INDEX',idx)]))
        return next(v for k,v in d.items() if field in k)
    queues={}
    for q in range(32):
        value=read('MyEgress.queue_packets',q,'COUNTER','PKTS')
        if value:queues[q]=value

    flows={}
    pipe=dev>>7
    def reg(name,idx):
        v=read('MyIngress.reg_'+name,idx,'REGISTER','MyIngress')
        return v[pipe] if isinstance(v,list) else v
    for f in range(1,11):
        n=reg('num',f)
        octets=reg('octets',f)
        ring=[16*f+(j%16) for j in range(n-16,n)]
        flows[f]=dict(num=n,octets=octets,length=[reg('length',x) for x in ring],
                      ticks=[reg('time',x) for x in ring])
        if n!=reg('num',f):raise RuntimeError('unstable snapshot: stop traffic first')
    print(json.dumps(dict(dev=dev,up=get(port,key)['$PORT_UP'],queues=queues,flows=flows)))
finally:
    client.tear_down_stream()
