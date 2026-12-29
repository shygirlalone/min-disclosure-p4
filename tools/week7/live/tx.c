#include <infiniband/verbs.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include <assert.h>
#define N 32
static long now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000L+t.tv_nsec;}
int main(int argc,char **argv){
 assert(argc==2);int rate=atoi(argv[1]);assert(rate>=2&&rate<=10);
 int count;struct ibv_device **list=ibv_get_device_list(&count);struct ibv_context *c=NULL;
 for(int i=0;i<count;i++)if(!strcmp(ibv_get_device_name(list[i]),"mlx5_1"))c=ibv_open_device(list[i]);
 assert(c);struct ibv_pd *pd=ibv_alloc_pd(c);struct ibv_cq *cq=ibv_create_cq(c,1024,NULL,NULL,0);
 struct ibv_qp_init_attr a={.send_cq=cq,.recv_cq=cq,.cap={.max_send_wr=1024,.max_recv_wr=1,.max_send_sge=1,.max_recv_sge=1},.qp_type=IBV_QPT_RAW_PACKET};
 struct ibv_qp *q=ibv_create_qp(pd,&a);assert(q);
 struct ibv_qp_attr v={.qp_state=IBV_QPS_INIT,.port_num=1};
 assert(!ibv_modify_qp(q,&v,IBV_QP_STATE|IBV_QP_PORT));v.qp_state=IBV_QPS_RTR;assert(!ibv_modify_qp(q,&v,IBV_QP_STATE));v.qp_state=IBV_QPS_RTS;assert(!ibv_modify_qp(q,&v,IBV_QP_STATE));
 static unsigned char b[N][256];assert(fread(b,256,N,stdin)==N);
 struct ibv_mr *mr=ibv_reg_mr(pd,b,sizeof b,IBV_ACCESS_LOCAL_WRITE);assert(mr);
 struct ibv_send_wr w[N]={0},*bad; struct ibv_sge g[N];
 for(int i=0;i<N;i++){g[i]=(struct ibv_sge){(uintptr_t)b[i],256,mr->lkey};w[i].sg_list=&g[i];w[i].num_sge=1;w[i].opcode=IBV_WR_SEND;if(i<N-1)w[i].next=w+i+1;else w[i].send_flags=IBV_SEND_SIGNALED;}
 long start=now(),sent=0;int outstanding=0;
 while(now()-start<1000000000L){
 if(outstanding==16){struct ibv_wc wc[16];int n=ibv_poll_cq(cq,16,wc);assert(n>=0);for(int i=0;i<n;i++)assert(wc[i].status==IBV_WC_SUCCESS);outstanding-=n;if(n==0)continue;}
 if((now()-start)*rate<sent*2240L)continue;
 assert(!ibv_post_send(q,w,&bad));sent+=N;outstanding++;}
 while(outstanding){assert(now()-start<2000000000L);struct ibv_wc wc;int n=ibv_poll_cq(cq,1,&wc);assert(n>=0);if(n){assert(wc.status==IBV_WC_SUCCESS);outstanding--;}}
 printf("%ld %ld\n",sent,now()-start);return 0;
}
