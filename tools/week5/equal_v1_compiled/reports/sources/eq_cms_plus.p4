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
    bit<32> qnum; bit<32> qsum; bit<32> qsq; bit<32> old0; bit<32> old1; bit<32> old2;
}
header plus_t {
    bit<32> magic_flags; bit<64> cat; bit<32> psn; bit<32> pse;
    bit<8> kind; bit<8> len_integrity; bit<8> val;
}
struct headers { eth_t eth; ip_t ip; udp_t udp; probe_t p; plus_t pl;  }
struct metadata {
    bit<8> decision; bit<5> a; bit<5> b; bit<5> c; bit<32> stamp;
    bit<8> flow; 
     bit<32> cached; bit<32> val;
    bit<32> square; bit<8> slot;
}
parser MyIngressParser(packet_in pkt, out headers h, out metadata m,
                       out ingress_intrinsic_metadata_t im) {
    state start { pkt.extract(im); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; m.decision=0; m.a=0; m.b=0; m.c=0; m.stamp=0; transition port_meta; }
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
        transition select(h.p.mode) { 1: plus_ext; default: accept; }
    }
    state plus_ext {
        pkt.extract(h.pl);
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
        key = { h.ip.src: exact; h.ip.dst: exact; h.udp.sport: exact; h.pl.cat: exact; }
        actions = { index_flow; NoAction; }
        size = 16;
        const default_action = NoAction();
        const entries = {
            (0xc0000201, 0xc0000202, 40001, 1): index_flow(1);
            (0xc0000201, 0xc0000202, 40002, 2): index_flow(2);
            (0xc0000201, 0xc0000202, 40003, 3): index_flow(3);
            (0xc0000201, 0xc0000202, 40004, 4): index_flow(4);
            (0xc0000201, 0xc0000202, 40005, 5): index_flow(5);
            (0xc0000201, 0xc0000202, 40006, 6): index_flow(6);
            (0xc0000201, 0xc0000202, 40007, 7): index_flow(7);
            (0xc0000201, 0xc0000202, 40008, 8): index_flow(8);
            (0xc0000201, 0xc0000202, 40009, 9): index_flow(9);
            (0xc0000201, 0xc0000202, 40010, 10): index_flow(10);
        }
    }
    action place(bit<5> x, bit<5> y, bit<5> z) {
        m.a=x; m.b=y; m.c=z; 
    }
    table addresses {
        key = { h.p.seed: exact; h.udp.sport: exact; }
        actions = { place; NoAction; }
        size = 4096;
        const default_action = NoAction();
        const entries = {
#include "indices.p4"
        }
    }
    Register<bit<32>, bit<6>>(64) reg_row0;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row0) inc_row0 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<6>>(64) reg_row1;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row1) inc_row1 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<6>>(64) reg_row2;
    RegisterAction<bit<32>, bit<6>, bit<32>>(reg_row2) inc_row2 = {
        void apply(inout bit<32> v, out bit<32> old) { old=v; v=v+1; }
    };

    Register<bit<32>, bit<8>>(16) last_psn;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_psn) save_psn = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = h.pl.psn;
        }
    };
    Register<bit<32>, bit<8>>(16) last_pse;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_pse) save_pse = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = h.pl.pse;
        }
    };
    Register<bit<32>, bit<8>>(16) last_sent;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_sent) save_sent = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = m.stamp;
        }
    };
    Register<bit<32>, bit<8>>(16) last_echo;
    RegisterAction<bit<32>, bit<8>, bit<32>>(last_echo) save_echo = {
        void apply(inout bit<32> cell, out bit<32> old) {
            old = cell;
            cell = m.stamp;
        }
    };
    Counter<bit<64>, bit<8>>(16, CounterType_t.PACKETS) observations;

    apply {
        dm.drop_ctl=1;
        tm.ucast_egress_port=im.ingress_port;
        tm.qid=0;
        if (im.ingress_port==164 && pm.parser_err==0) {
            if (h.p.isValid() && h.p.magic==0x4531 && h.p.mode==1
                    && h.p.id!=0 && h.udp.csum==0) {
                if (h.pl.isValid()) {
                    if (flows.apply().hit) {
                        if (addresses.apply().hit) {
                            if (h.pl.magic_flags==0xd8007ff1) {
                                if (h.pl.psn!=0) {
                                    if (h.pl.kind==0x43) {
                                        if (h.pl.len_integrity==7) {
                                            if ((h.pl.val==0 || h.pl.val==1)) {
                    bit<6> i0; bit<6> i1; bit<6> i2;
                    h.p.t_in=pm.global_tstamp[31:0];
                    m.decision=h.pl.val;
                    m.stamp=pm.global_tstamp[31:0];
                    observations.count(m.flow);
                    if (h.pl.pse==0) {
                        save_psn.execute(m.flow); save_sent.execute(m.flow);
                    } else {
                        save_pse.execute(m.flow); save_echo.execute(m.flow);
                    }
                    
                    i0=m.decision[0:0] ++ m.a;
                    i1=m.decision[0:0] ++ m.b;
                    i2=m.decision[0:0] ++ m.c;
                    h.p.old0=inc_row0.execute(i0);
                    h.p.old1=inc_row1.execute(i1);
                    h.p.old2=inc_row2.execute(i2);
                    h.p.requested=m.decision;
                    dm.drop_ctl=0;
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
control MyIngressDeparser(packet_out pkt, inout headers h, in metadata m,
                          in ingress_intrinsic_metadata_for_deparser_t dm) {
    apply { pkt.emit(h.eth); pkt.emit(h.ip); pkt.emit(h.udp); pkt.emit(h.p); pkt.emit(h.pl);  }
}
parser MyEgressParser(packet_in pkt, out headers h, out metadata m,
                      out egress_intrinsic_metadata_t em) {
    state start { pkt.extract(em); m.flow=0; m.val=0; m.cached=0; m.square=0; m.slot=0; m.decision=0; m.a=0; m.b=0; m.c=0; m.stamp=0; transition parse_eth; }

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
