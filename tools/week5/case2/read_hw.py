"""Switch-side BFRT inspection. Port changes require explicit --enable."""
import os,sys,json,time
base=os.environ['SDE_INSTALL']+'/lib/python3.7/site-packages'
sys.path[:0]=[base,base+'/tofino',base+'/tofino/bfrt_grpc']
import bfrt_grpc.client as gc
name='week5_case2'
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

    result=dict(up=get(port,key)['$PORT_UP'],queues=queues)
    assert result['up']
    def change(t,keys,**kwargs):
        tab=info.table_get('tf1.tm.'+t)
        k=tab.make_key([gc.KeyTuple(a,b) for a,b in keys.items()])
        if '--enable' in sys.argv:
            data=[gc.DataTuple(a,**{('str_val' if type(b)==str else 'bool_val' if type(b)==bool else 'val'):b}) for a,b in kwargs.items()]
            tab.entry_mod(target,[k],[tab.make_data(data)],p4_name=name)
        result[t]=get(tab,k,False)
    change('port.sched_shaping',dict(dev_port=164),unit='BPS',max_rate=20000,max_burst_size=1024)
    change('port.sched_cfg',dict(dev_port=164),max_rate_enable=True)
    target=gc.Target(device_id=0,pipe_id=1)
    change('queue.sched_cfg',dict(pg_id=9,pg_queue=3),max_priority='HIGH')
    print(json.dumps(result))
finally:
    client.tear_down_stream()
