// Tofino-1 / TNA. Isolated single-port loopback benchmark only.
#include <core.p4>
#include <tna.p4>

header eth_t { bit<48> dst; bit<48> src; bit<16> etype; }
header ip_t {
    bit<8> ver_ihl; bit<8> tos; bit<16> len; bit<16> ident;
    bit<3> flags; bit<13> frag; bit<8> ttl; bit<8> proto;
    bit<16> csum; bit<32> src; bit<32> dst;
}
header udp_t { bit<16> sport; bit<16> dport; bit<16> len; bit<16> csum; }

// Lab command channel, not a full contract implementation.
// Test metadata. Time units and counter wrap are checked by the receiver.
header probe_t {
    bit<16> magic; bit<8> mode; bit<8> id; bit<16> trial; bit<16> serial;
    bit<32> t_in; bit<32> t_out; bit<32> depth; bit<32> delta;
    bit<8> qid; bit<8> requested; bit<8> seed; bit<8> hint;
    bit<32> qnum; bit<32> qsum; bit<32> qsq;
}
struct headers { eth_t eth; ip_t ip; udp_t udp; probe_t p;   }
struct metadata {
    bit<8> decision;
    bit<8> flow; 
     bit<32> cached; bit<32> val;
    bit<32> square; bit<8> slot;
}
parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; m.decision=0; transition port_meta; }
    state port_meta { pkt.advance(PORT_METADATA_SIZE); transition ethernet; }
    state ethernet {
        pkt.extract(h.eth);
        transition select(h.eth.etype) {  0x0800: ipv4; default: accept; }
    }
    state ipv4 {
        pkt.extract(h.ip);
        transition select(h.ip.ver_ihl, h.ip.proto, h.ip.flags[0:0], h.ip.frag) {
            (0x45, 17, 0, 0): udp;
            default: accept;
        }
    }
    state udp {
        pkt.extract(h.udp);
        transition select(h.udp.dport) { 443: probe; default: accept; }
    }
    state probe {
        pkt.extract(h.p);
        transition accept;
    }
}

control MyIngress(inout headers h, inout metadata m,
        in ingress_intrinsic_metadata_t im,
        in ingress_intrinsic_metadata_from_parser_t pm,
        inout ingress_intrinsic_metadata_for_deparser_t dm,
        inout ingress_intrinsic_metadata_for_tm_t tm) {




    action index_flow(bit<8> f) { m.flow=f; }
    table flows {
        key = { h.ip.src: exact; h.ip.dst: exact; h.udp.sport: exact; }
        actions = { index_flow; NoAction; }
        size = 16;
        const default_action = NoAction();
        const entries = {
            (0xc0000201, 0xc0000202, 40001): index_flow(1);
            (0xc0000201, 0xc0000202, 40002): index_flow(2);
            (0xc0000201, 0xc0000202, 40003): index_flow(3);
            (0xc0000201, 0xc0000202, 40004): index_flow(4);
            (0xc0000201, 0xc0000202, 40005): index_flow(5);
            (0xc0000201, 0xc0000202, 40006): index_flow(6);
            (0xc0000201, 0xc0000202, 40007): index_flow(7);
            (0xc0000201, 0xc0000202, 40008): index_flow(8);
            (0xc0000201, 0xc0000202, 40009): index_flow(9);
            (0xc0000201, 0xc0000202, 40010): index_flow(10);
        }
    }

    apply {
        dm.drop_ctl=1;
        tm.ucast_egress_port=im.ingress_port;
        tm.qid=0;
        if (im.ingress_port==164 && pm.parser_err==0) {
            if (h.p.isValid() && h.p.magic==0x4532 && h.p.mode==4
                    && h.p.id!=0 && h.udp.csum==0) {
                if (flows.apply().hit) {
                    if ((h.p.hint==0 || h.p.hint==3)) {
                    
                    h.p.t_in=pm.global_tstamp[31:0];
                    m.decision=h.p.hint;
                    tm.qid=m.decision[4:0];
                    h.p.requested=m.decision;
                    dm.drop_ctl=0;
                    }
                }
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.p);   }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; m.decision=0; transition parse_eth; }

    state parse_eth {
        pkt.extract(h.eth);
        transition select(h.eth.etype) { 0x0800: parse_ip; default: accept; }
    }
    state parse_ip { pkt.extract(h.ip); transition parse_udp; }
    state parse_udp { pkt.extract(h.udp); transition parse_probe; }
    state parse_probe { pkt.extract(h.p); transition accept; }
}
control MyEgress(inout headers h, inout metadata m, in egress_intrinsic_metadata_t em,
                 in egress_intrinsic_metadata_from_parser_t pm,
                 inout egress_intrinsic_metadata_for_deparser_t dm,
                 inout egress_intrinsic_metadata_for_output_port_t om) {
    Counter<bit<64>, bit<5>>(32, CounterType_t.PACKETS) queue_packets;
    apply {
        if (h.p.isValid()) {
            h.p.t_out=pm.global_tstamp[31:0];
            h.p.depth=(bit<32>)em.enq_qdepth;
            h.p.delta=(bit<32>)em.deq_timedelta;
            h.p.qid=(bit<8>)em.egress_qid;
            queue_packets.count(em.egress_qid);
        }
    }
}
control MyEgressDeparser(packet_out pkt, inout headers h, in metadata m,
                         in egress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.p); }
}
Pipeline(MyIngressParser(), MyIngress(), MyIngressDeparser(),
         MyEgressParser(), MyEgress(), MyEgressDeparser()) pipe;
Switch(pipe) main;
